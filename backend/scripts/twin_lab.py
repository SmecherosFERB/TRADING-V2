"""Do the signals beat random entries? (round 3 of the new-edges program; the rule is in the spec)

Every trade meets 20 random twins: same stock or coin, same calendar year, same market state, still in the list, entered at
the next open with the same stop distance, exit rule and costs.

Usage:  uv run python scripts/twin_lab.py --stocks DIR --old DIR --crypto DIR --members CSV [--json out.json]
"""
from __future__ import annotations

import argparse
import json
import math
import random
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from app.config import strategy_scope  # noqa: E402
from app.engine.odds import _params, _trades, exit_kwargs, simulate_from_levels, trade_rules  # noqa: E402
from app.engine.setups.base import clean  # noqa: E402
from app.store import BarStore  # noqa: E402
from scripts.account_lab import CoinMembers, Members  # noqa: E402

TWINS, UNSEEN = 20, (pd.Timestamp("2008-01-01"), pd.Timestamp("2016-11-30"))
CUT = pd.Timestamp("2023-12-23")


def listed(members: Members | CoinMembers, sym: str, index: pd.DatetimeIndex) -> np.ndarray:
    if isinstance(members, CoinMembers):
        return members.table[sym].reindex(index).fillna(False).to_numpy(bool)
    return np.array([sym.split("#")[0] in members.on(d) for d in index])


def bull_flag(bench: pd.DataFrame, index: pd.DatetimeIndex) -> np.ndarray:
    c = clean(bench)["close"]
    return (c > c.rolling(200).mean()).reindex(index, method="ffill").fillna(False).to_numpy(bool)


def one(job: tuple) -> list[dict]:
    """The setup's trades on one symbol, each with the average result of its random twins."""
    folder, market, sym, setup, ok, bull, last = job
    b = clean(BarStore(Path(folder)).load(market, sym))
    if len(b) < 220:
        return []
    ended = b.index[-1] < last - pd.Timedelta(days=14)
    trades, _ = _trades(b, setup, market, 50, ended)
    with strategy_scope(setup):
        rules, kw = trade_rules(setup, market), _params(market)
        kw.update(target_r=rules["target_r"], max_bars=rules["max_bars"])
        ex = exit_kwargs(rules["mode"], market, "long", b)
    e20, at, limit = ex.pop("ema20", None), ex.pop("atr", None), max(ex["trail_max_bars"], kw["max_bars"]) + 1
    years, out = b.index.year.to_numpy(), []
    warm = np.arange(len(b)) >= 60
    for t in trades:
        i = b.index.get_loc(pd.Timestamp(t["signal_date"]))
        if not ok[i] or not t["risk_frac"]:
            continue
        pool = np.flatnonzero(ok & warm & (years == years[i]) & (bull == bull[i]))
        pool = pool[(pool != i) & (pool < len(b) - 1)]
        if len(pool) < 20:
            continue
        rng, twins = random.Random(f"{sym}|{setup}|{t['signal_date']}"), []
        for j in rng.sample(list(pool), min(TWINS, len(pool))):
            leg = b.iloc[j + 1:j + 1 + limit]
            stop = float(leg["open"].iloc[0]) * (1 - t["risk_frac"])
            r = simulate_from_levels(leg, "next_open", None, stop, **kw, **ex, ended=ended and j + 1 + limit >= len(b),
                                     ema20=None if e20 is None else e20[j + 1:], atr=None if at is None else at[j + 1:]).r
            if r is not None:
                twins.append(r)
        if twins:
            out.append({"symbol": sym, "day": pd.Timestamp(t["signal_date"]), "r": t["r"], "twin": float(np.mean(twins))})
    return out


def weekly_t(d: pd.DataFrame) -> tuple[float, int]:
    """t of (trade − twins) with every calendar week as one observation."""
    w = (d["r"] - d["twin"]).groupby(d["day"].dt.to_period("W")).mean()
    return (float(w.mean() / (w.std() / math.sqrt(len(w)))), len(w)) if len(w) > 2 else (0.0, len(w))


def show(name: str, d: pd.DataFrame) -> dict:
    t, weeks = weekly_t(d)
    out = {"n": len(d), "r": float(d["r"].mean()), "twin": float(d["twin"].mean()), "t": t, "weeks": weeks}
    print(f"  {name:24s} {out['n']:6d} trades  signal {out['r']:+.3f} R   random twins {out['twin']:+.3f} R   difference "
          f"{out['r'] - out['twin']:+.3f}  t {t:5.2f} ({weeks} weeks)", flush=True)
    return out


def jobs_for(folder: str, market: str, members, bench: str, setup: str) -> list[tuple]:
    store = BarStore(Path(folder))
    b = store.load(market, bench)
    out = []
    for p in sorted((store.root / market).glob("*.parquet")):
        if market == "stocks" and p.stem in ("SPY", "QQQ"):
            continue
        x = clean(store.load(market, p.stem))
        ok = listed(members, p.stem, x.index)
        if ok.any():
            out.append((folder, market, p.stem, setup, ok, bull_flag(b, x.index), b.index[-1]))
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    for x in ("stocks", "old", "crypto", "members"):
        ap.add_argument(f"--{x}", required=True)
    ap.add_argument("--json", type=Path)
    a = ap.parse_args()
    members, coins, res = Members(Path(a.members)), CoinMembers(BarStore(Path(a.crypto))), {}
    with ProcessPoolExecutor(4) as pool:
        def run(folder, market, mem, bench, setup) -> pd.DataFrame:
            return pd.DataFrame([r for rs in pool.map(one, jobs_for(folder, market, mem, bench, setup), chunksize=8) for r in rs])

        for setup in ("pullback", "momentum_burst"):
            print(f"stocks {setup}")
            old = run(a.old, "stocks", members, "SPY", setup)
            old = old[(old["day"] >= UNSEEN[0]) & (old["day"] <= UNSEEN[1])]
            new = run(a.stocks, "stocks", members, "SPY", setup)
            unseen, seen, whole = show("unseen 2008 → 2016-11", old), show("2016-12 → 2026", new), show("all", pd.concat([old, new]))
            show("  of which recent", new[new["day"] >= CUT])
            keep = whole["t"] >= 2 and whole["r"] > whole["twin"] and unseen["r"] > 0
            res[f"stocks {setup}"] = {"unseen": unseen, "seen": seen, "all": whole, "keep": keep}
            print("  →", "KEEP" if keep else "SWITCH OFF")
        for setup in ("high52", "momentum_burst"):
            print(f"crypto {setup}")
            d = run(a.crypto, "crypto", coins, "BTC", setup)
            whole = show("all", d)
            show("  of which recent", d[d["day"] >= CUT])
            res[f"crypto {setup}"] = {"all": whole, "keep": whole["t"] >= 2 and whole["r"] > whole["twin"]}
            print("  →", "KEEP" if res[f"crypto {setup}"]["keep"] else "SWITCH OFF")
    if a.json:
        a.json.write_text(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
