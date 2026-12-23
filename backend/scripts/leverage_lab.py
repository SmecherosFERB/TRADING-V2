"""Candidate L1 of the new-edges program: the account without signals (Core 90%, fast crypto trend 10%) at 1× and 1.5×.

Usage:  uv run python scripts/leverage_lab.py --stocks DIR --crypto DIR --etfs DIR --members CSV
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pandas as pd  # noqa: E402

from app.config import set_overrides  # noqa: E402
from scripts.account_lab import Data, costs, hold, world  # noqa: E402
from scripts.edge_stats import CUT, line, parts  # noqa: E402
from scripts.idle_lab import trading_bills  # noqa: E402

SETTINGS = {"strategies.momentum_portfolio.markets.crypto": False, "strategies.core_book.capital_pct": 90}
TIMES, SPREAD = 1.5, 0.015


def geared(ret: pd.Series, rf: pd.Series, times: float, spread: float) -> pd.Series:
    """`times` × the account, the rest borrowed at T-bills + `spread` a year; set back to `times` each month end."""
    ends = set(pd.Series(ret.index, index=ret.index).groupby(ret.index.to_period("M")).max())
    assets, debt, out = times, times - 1, []
    for d, r in ret.items():
        before = assets - debt
        assets, debt = assets * (1 + r), debt * (1 + rf[d] + spread / 252)
        out.append((assets - debt) / before - 1)
        if d in ends:
            assets, debt = times * (assets - debt), (times - 1) * (assets - debt)
    return pd.Series(out, ret.index)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    for x in ("stocks", "crypto", "etfs", "members"):
        ap.add_argument(f"--{x}", required=True)
    a = ap.parse_args()
    d, ok = Data(a.stocks, a.crypto, a.etfs, a.members), []
    for k in (1.0, 2.0):
        set_overrides({**costs(k), **SETTINGS})
        w = world(d, [])
        rf = trading_bills(Path(a.etfs), w.index)
        ret = w.replay(0)["equity"].pct_change().dropna()
        spy = parts(hold(w.spy, w.index).pct_change().dropna(), rf, 252)
        big = parts(geared(ret, rf, TIMES, SPREAD), rf, 252)
        print(line(f"account ×{k:g} costs", one := parts(ret, rf, 252)), f"older a year {one['older']['cagr'] * 100:+.1f}%")
        print(line(f"  at {TIMES}×", big), f"older a year {big['older']['cagr'] * 100:+.1f}%")
        ok += [big[p]["cagr"] > spy[p]["cagr"] for p in ("older", "recent")] + [big["all"]["dd"] > spy["all"]["dd"]]
        yearly = lambda r: {int(y): round(float((1 + v).prod() - 1), 3) for y, v in r.groupby(r.index.year)}   # noqa: E731
        print("  by year", yearly(ret))
    print(line("SPY", spy), f"older a year {spy['older']['cagr'] * 100:+.1f}%")
    print("  by year", yearly(hold(w.spy, w.index).pct_change().dropna()), "\nrecent starts", CUT.date())
    print("L1:", "PASS" if all(ok) else "fail", ok)


if __name__ == "__main__":
    main()
