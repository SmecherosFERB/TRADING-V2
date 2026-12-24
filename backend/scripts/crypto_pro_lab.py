"""Crypto Pro as it comes: replay the page's own code on Binance's minutes (round 22 in the new-edges spec).

Usage:  uv run python scripts/crypto_pro_lab.py --data DIR [--out app/research/crypto_pro_test.json]
Downloads what is missing into DIR (about 400 MB of zips, 600 MB on disk), then runs crypto_pro_replay.mjs in Node.
"""
from __future__ import annotations

import argparse
import json
import subprocess
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd
from binance_archive import ROOTS, as_time, rows

COINS = ["BTC", "ETH", "SOL", "BNB", "XRP", "DOGE"]
MONTHS = [str(m) for m in pd.period_range("2024-01", "2026-11", freq="M")]
SPLIT = "2026-01-01"
REPLAY = Path(__file__).with_name("crypto_pro_replay.mjs")


def minutes(coin: str, folder: Path) -> Path:
    """One file of float64: time in ms, open, high, low, close, volume, a minute after the other."""
    path = folder / f"{coin}.f64"
    if path.exists():
        return path
    parts = []
    for m in MONTHS:
        df = rows(f"{ROOTS['spot']}{coin}USDT/1m/{coin}USDT-1m-{m}.zip")
        if df is None:
            raise SystemExit(f"no minutes of {coin} for {m}")
        parts.append(df[pd.to_numeric(df[0], errors="coerce").notna()].iloc[:, :6].astype(float))
    df = pd.concat(parts)
    df[0] = as_time(df[0]).astype("datetime64[ms]").astype("int64").astype(float)
    df = df.drop_duplicates(0).sort_values(0)
    folder.mkdir(parents=True, exist_ok=True)
    df.to_numpy(np.float64).tofile(path)
    return path


def replay(job: tuple[Path, str, bool]) -> pd.DataFrame:
    path, tf, costs = job
    out = subprocess.run(["node", str(REPLAY), str(path), tf, "costs" if costs else "free"], check=True, capture_output=True, text=True)
    t = pd.DataFrame(json.loads(out.stdout), columns=["opened", "closed", "side", "reason", "pnl", "notional"])
    return t.assign(coin=path.stem, day=pd.to_datetime(t["closed"], unit="ms").dt.normalize())


def summary(t: pd.DataFrame) -> dict:
    """The average trade in % of the amount at stake (balance × 40), and of the balance; t on daily sums."""
    days = t.groupby("day")["pnl"].sum()
    days = days.reindex(pd.date_range(days.index[0], days.index[-1]), fill_value=0)
    return {"trades": len(t), "win_rate": round(float((t["pnl"] > 0).mean()), 4),
            "avg_pct_of_notional": round(float((t["pnl"] / t["notional"]).mean() * 100), 4),
            "avg_pct_of_balance": round(float(t["pnl"].mean() / 1000 * 100), 3),
            "t": round(float(days.mean() / days.std() * np.sqrt(len(days))), 2),
            "reasons": t["reason"].value_counts(normalize=True).round(3).to_dict()}


def lasts(t: pd.DataFrame, level: float) -> np.ndarray:
    """Days until a compounding balance started on each day falls below `level` of its start (nan: it never did)."""
    t = t.sort_values("closed")
    grow, when = np.log(np.maximum(1 + t["pnl"].to_numpy() / 1000, 1e-9)), t["closed"].to_numpy() / 864e5
    out = []
    for start in np.arange(np.ceil(when[0]), when[-1] - 90):   # at least 90 days to fall in
        i = np.searchsorted(when, start)
        below = np.flatnonzero(np.cumsum(grow[i:]) <= np.log(level))
        out.append(when[i + below[0]] - start if len(below) else np.nan)
    return np.array(out)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--data", type=Path, required=True)
    ap.add_argument("--out", type=Path)
    a = ap.parse_args()
    with ThreadPoolExecutor(6) as pool:
        files = list(pool.map(lambda c: minutes(c, a.data), COINS))
    print("minutes ready", flush=True)
    tfs = ["5m", "1m", "3m", "15m"]
    jobs = [(f, tf, costs) for tf in tfs for costs in (True, False) for f in files]
    with ThreadPoolExecutor(4) as pool:
        done = dict(zip(jobs, pool.map(replay, jobs), strict=True))
    res: dict = {"made": date.today().isoformat(), "from": MONTHS[0], "to": MONTHS[-1], "coins": COINS, "timeframes": {}}
    for tf in tfs:
        paid, free = (pd.concat([done[(f, tf, c)] for f in files]) for c in (True, False))
        res["timeframes"][tf] = {"all": summary(paid), "to_2025": summary(paid[paid["day"] < SPLIT]),
                                 "2026": summary(paid[paid["day"] >= SPLIT]), "no_costs": summary(free),
                                 "by_coin": {f.stem: summary(done[(f, tf, True)])["avg_pct_of_notional"] for f in files}}
        for name, level in (("half", 0.5), ("tenth", 0.1)):
            d = np.concatenate([lasts(done[(f, tf, True)], level) for f in files])
            res["timeframes"][tf][f"days_to_{name}"] = {"median": round(float(np.median(np.nan_to_num(d, nan=1e9))), 1),
                                                         "never_pct": round(float(np.isnan(d).mean() * 100), 1)}
    d = res["timeframes"]["5m"]
    res["passes"] = bool(d["to_2025"]["avg_pct_of_notional"] > 0 and d["2026"]["avg_pct_of_notional"] > 0 and d["all"]["t"] > 2)
    text = json.dumps(res, indent=1)
    print(text)
    if a.out:
        a.out.write_text(text + "\n")


if __name__ == "__main__":
    main()
