"""Which account is too small for the Core book: fees per order against a plain 60/40 that hardly trades (rule in the spec, fixed first).

Usage: uv run python scripts/small_account_lab.py   (downloads everything from Yahoo)
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.engine.corebook.book import targets  # noqa: E402
from app.engine.corebook.sleeves import week_ends  # noqa: E402
from scripts.corebook_history_lab import balanced, bond_returns, new_prices, old_prices, stats  # noqa: E402
from scripts.corebook_orders_lab import replay  # noqa: E402
from scripts.corebook_wider_lab import START  # noqa: E402

SHARES = (0.0, 0.00005, 0.0001, 0.0002, 0.0003, 0.0005, 0.001, 0.002)       # fee per order ÷ money in the book
BANDS = {"weekly, 2.5%": 0.025, "weekly, 10%": 0.10}


def with_fees(equity: pd.Series, orders_a_year: float, share: float) -> pd.Series:
    """The fees spread evenly over the year: the share of the book per order times the orders."""
    return equity * (1 - share * orders_a_year / 252) ** np.arange(len(equity))


def main() -> None:
    old, old_bills = old_prices()
    new, new_bills = new_prices()
    periods = [(old, old_bills, START, None), (new, new_bills, "2007-06-01", "2017-12-31"), (new, new_bills, "2018-01-01", None)]
    lines: dict[str, list[tuple[pd.Series, float, pd.Series]]] = {}
    for px, bills, a, b in periods:
        want = targets(px)[a:b]
        for name, band in BANDS.items():
            eq, n = replay(px[a:b], want, bills[a:b], band, week_ends(px[a:b].index))
            lines.setdefault(name, []).append((eq, n, bills))
        lines.setdefault("60/40", []).append((balanced(px[a:b], bond_returns(px)[a:b], 0.0005), 2.0, bills))
    print("a year, Sharpe above T-bills, worst drop: 1987–2007 | 2007–2017 | 2018–2026")
    for share in SHARES:
        print(f"\nfee per order = {share:.3%} of the book ($1 on ${1 / share:,.0f})" if share else "\nno fee per order")
        worst = {}
        for name, parts in lines.items():
            s = [stats(with_fees(eq, n, share), bills, None, None) for eq, n, bills in parts]
            worst[name] = min(x["sharpe"] for x in s)
            print(f"  {name:13}", " | ".join(f"{x['a_year']:+.1%} {x['sharpe']:.2f} {x['worst']:.1%}" for x in s), f"  worst {worst[name]:.2f}")
        print("  best:", max(worst, key=worst.get))


if __name__ == "__main__":
    main()
