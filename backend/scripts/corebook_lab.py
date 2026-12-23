"""Rule 1 of the Core book design (docs/superpowers/specs/2026-12-23-core-book-design.md): each sleeve on its own.

Usage:  uv run python scripts/corebook_lab.py --prices <dir with SPY.parquet … BIL.parquet IRX.parquet BTC-USD.parquet>
            --recent-from 2023-12-23 --end 2026-12-03 [--cost-times 2]

The T-bill side of a trade isn't charged separately: `cost_of` is a round-trip cost and is charged on every side.
"""
from __future__ import annotations

import argparse
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pandas as pd  # noqa: E402

from app.engine.corebook import book  # noqa: E402
from app.engine.corebook.simulate import simulate  # noqa: E402
from app.engine.corebook.sleeves import COINS, SLEEVES, TREND_ASSETS  # noqa: E402
from app.engine.costs import cost_of  # noqa: E402

FIRST, OLDER = "2007-06-01", "2017-12-29"
MIN_SHARPE = 0.3


def load(folder: Path, end: str) -> tuple[pd.DataFrame, pd.Series, pd.Series]:
    """Closes on SPY's days, the T-bill fund's daily return, and the risk-free daily return (^IRX)."""
    read = lambda n: pd.read_parquet(folder / f"{n}.parquet")["close"]   # noqa: E731
    closes = {s: read(f"{s}-USD" if s in COINS else s) for s in (*TREND_ASSETS, "BIL", "IRX")}
    px = book.align(closes).loc[:end]
    return px.drop(columns=["IRX", "BIL"]), px["BIL"].pct_change(fill_method=None).fillna(0.0), px["IRX"].ffill() / 100 / 252


def excess_stats(equity: pd.Series, rf: pd.Series) -> dict:
    r = equity.pct_change().dropna()
    x = r - rf.reindex(r.index).fillna(0.0)
    years = len(r) / 252
    return {"cagr": float((equity.iloc[-1] / equity.iloc[0]) ** (1 / years) - 1),
            "sharpe": float(x.mean() / x.std() * math.sqrt(252)) if x.std() > 0 else 0.0,
            "dd": float((equity / equity.cummax() - 1).min())}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--prices", required=True, type=Path)
    ap.add_argument("--recent-from", required=True)
    ap.add_argument("--end", required=True)
    ap.add_argument("--cost-times", type=float, default=1.0)
    a = ap.parse_args()
    px, bills, rf = load(a.prices, a.end)
    cost = {s: a.cost_times * cost_of("crypto" if s in COINS else "stocks") for s in px}
    periods = {"crisis check": (FIRST, OLDER), "older": (OLDER, a.recent_from), "recent": (a.recent_from, a.end)}

    def row(name: str, eq: pd.Series, turnover: pd.Series | None = None) -> dict:
        st = {p: excess_stats(eq.loc[s:e], rf) for p, (s, e) in periods.items()}
        extra = f" | traded {turnover.loc[FIRST:].mean() * 252:.1f}x a year" if turnover is not None else ""
        print(f"{name:14s}" + " | ".join(f"{p}: {v['cagr'] * 100:+5.1f}% Sh {v['sharpe']:+.2f} DD {v['dd'] * 100:5.1f}%"
                                         for p, v in st.items()) + extra)
        return st

    spy = row("SPY", px["SPY"] / px["SPY"].iloc[0])
    for name, f in SLEEVES.items():
        r = simulate(px, f(px), cost, bills)
        st = row(name, r.equity, r.turnover)
        ok = all(st[p]["sharpe"] > MIN_SHARPE and st[p]["dd"] > spy[p]["dd"] for p in periods)
        print(f"{'':14s} {'passes' if ok else 'fails'} rule 1")
    w = book.targets(px)
    r = simulate(px, w, cost, bills)
    row("Core book", r.equity, r.turnover)
    print(f"coins: {w[list(COINS)].sum(axis=1).loc[OLDER:].mean():.3f} of the book on average since {OLDER}")


if __name__ == "__main__":
    main()
