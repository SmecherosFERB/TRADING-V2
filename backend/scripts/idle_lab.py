"""Round 2 of the new-edges program: what the idle half of the account should hold (rules in the spec, fixed first).

Usage:  uv run python scripts/idle_lab.py --stocks DIR --crypto DIR --etfs DIR --members CSV --vix DIR --cache trades.pkl
DIR of --vix holds CBOE's VIX.csv and VIX3M.csv.
"""
from __future__ import annotations

import argparse
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from statistics import median

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pandas as pd  # noqa: E402

from app.config import set_overrides  # noqa: E402
from app.engine.account_sim import Idle, simulate_account  # noqa: E402
from app.engine.setups.base import clean  # noqa: E402
from app.store import BarStore  # noqa: E402
from scripts.account_lab import Data, costs, hold, load_trades, world  # noqa: E402
from scripts.edge_stats import bill_returns, parts  # noqa: E402

MOVE = 0.0005
DECIDED = {"strategies.momentum_portfolio.markets.crypto": False, "strategies.core_book.capital_pct": 40}
CORE = {"E1": 60, "E2": 80}


def cboe(path: Path) -> pd.Series:
    d = pd.read_csv(path)
    return pd.Series(d["CLOSE"].to_numpy(float), pd.to_datetime(d["DATE"], format="%m/%d/%Y"))


def switched(on: pd.Series, spy: pd.Series, bills: pd.Series, cost: float) -> pd.Series:
    """Daily return of SPY while `on`, else T-bills. A close decides, the next close trades, the day after earns."""
    held = on.shift(1).fillna(False).astype(bool)             # position after today's close
    before = held.shift(1).fillna(False).astype(bool)         # position during today
    return spy.where(before, bills) - 2 * cost * (held != before)


def idle_for(kind: str, etfs: Path, vix: Path, index: pd.DatetimeIndex, times: float) -> Idle | None:
    if kind == "base":
        return None
    rf, cost = bill_returns(etfs), MOVE * times
    spy = clean(BarStore(etfs).load("stocks", "SPY"))["close"]
    # a trading day's bill return covers the whole gap since the last one (weekends included)
    bill = (1 + rf).cumprod().reindex(spy.index).ffill().pct_change().fillna(0.0)
    if kind == "E3":
        bill = switched(spy > spy.rolling(200).mean(), spy.pct_change().fillna(0.0), bill, cost)
    if kind == "E4":
        near, far = cboe(vix / "VIX.csv").align(cboe(vix / "VIX3M.csv"), join="inner")
        curve = (near < far).reindex(spy.index, method="ffill").fillna(False).astype(bool)
        bill = switched(curve, spy.pct_change().fillna(0.0), bill, cost)
    return Idle(bill.reindex(index).fillna(0.0), cost)


def run(job: tuple) -> list[dict]:
    d, times, kind, trades, vix, orders = job
    core = {"strategies.core_book.capital_pct": CORE[kind]} if kind in CORE else {}
    set_overrides({**costs(times), **DECIDED, **core})
    w = world(d, trades)
    idle = idle_for(kind, Path(d.etfs), vix, w.index, times)
    rf = trading_bills(Path(d.etfs), w.index)
    return [parts(simulate_account(w.parts, w.trades, w.index, seed=k, idle=idle, **w.limits)["equity"].pct_change().dropna(), rf, 252)
            for k in range(orders)]


def trading_bills(etfs: Path, index: pd.DatetimeIndex) -> pd.Series:
    return (1 + bill_returns(etfs)).cumprod().reindex(index).ffill().pct_change().fillna(0.0)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    for x in ("stocks", "crypto", "etfs", "members"):
        ap.add_argument(f"--{x}", required=True)
    ap.add_argument("--vix", type=Path, required=True)
    ap.add_argument("--cache", type=Path)
    ap.add_argument("--orders", type=int, default=40)
    ap.add_argument("--json", type=Path)
    a = ap.parse_args()
    d = Data(a.stocks, a.crypto, a.etfs, a.members)
    kinds, levels = ("base", "B1", "E1", "E2", "E3", "E4"), (1.0, 2.0)
    with ProcessPoolExecutor(4) as pool:
        trades = load_trades(d, levels, a.cache, pool)
        jobs = [(d, k, x, trades[k], a.vix, a.orders) for x in kinds for k in levels]
        res = dict(zip([(j[2], j[1]) for j in jobs], pool.map(run, jobs), strict=True))
    mid = lambda rows, p, k: median(r[p][k] for r in rows)   # noqa: E731
    out = {}
    for x in kinds:
        ref = "base" if x == "B1" else "B1"
        cells, wins = [], {}
        for k in levels:
            r = res[x, k]
            print(f"{x:5s} ×{k:g} excess Sharpe older {mid(r, 'older', 'sharpe'):.2f} recent {mid(r, 'recent', 'sharpe'):.2f} all {mid(r, 'all', 'sharpe'):.2f} | "
                  f"a year {mid(r, 'all', 'cagr') * 100:+.1f}% older {mid(r, 'older', 'cagr') * 100:+.1f}% recent {mid(r, 'recent', 'cagr') * 100:+.1f}% | "
                  f"worst drop {mid(r, 'all', 'dd') * 100:.1f}%")
            out[f"{x} x{k:g}"] = {p: {m: mid(r, p, m) for m in ("sharpe", "cagr", "dd", "vol")} for p in ("older", "recent", "all")}
            if x != "base":
                b = res[ref, k]
                for p in ("older", "recent"):
                    wins[f"×{k:g} {p}"] = sum(v[p]["sharpe"] > w[p]["sharpe"] for v, w in zip(r, b, strict=True)) / a.orders
                    cells.append(mid(r, p, "sharpe") > mid(b, p, "sharpe") and (x == "B1" or wins[f"×{k:g} {p}"] >= 0.6))
                if x != "B1":
                    cells.append(mid(r, "all", "dd") >= mid(b, "all", "dd") - 0.01)
        if x != "base":
            print(f"      → {'ADOPT' if all(cells) else 'reject'} against {ref} · paired wins {wins}")
            out[f"{x} verdict"] = {"adopt": all(cells), "wins": wins}
    set_overrides({})
    w = world(d, trades[1.0])
    s = parts(hold(w.spy, w.index).pct_change().dropna(), trading_bills(Path(d.etfs), w.index), 252)
    print(f"SPY      excess Sharpe older {s['older']['sharpe']:.2f} recent {s['recent']['sharpe']:.2f} all {s['all']['sharpe']:.2f} | a year "
          f"{s['all']['cagr'] * 100:+.1f}% older {s['older']['cagr'] * 100:+.1f}% recent {s['recent']['cagr'] * 100:+.1f}% | worst drop {s['all']['dd'] * 100:.1f}%")
    if a.json:
        a.json.write_text(json.dumps({**out, "SPY": s}, indent=1))


if __name__ == "__main__":
    main()
