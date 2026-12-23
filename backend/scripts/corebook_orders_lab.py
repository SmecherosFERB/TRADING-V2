"""Round 13: how many orders the Core book asks for, what minimum fees cost, and what trading less does to it.

Usage: uv run python scripts/corebook_orders_lab.py   (downloads everything from Yahoo)
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.engine.corebook.book import targets  # noqa: E402
from app.engine.corebook.simulate import next_weights  # noqa: E402
from app.engine.corebook.sleeves import week_ends  # noqa: E402
from scripts.corebook_history_lab import new_prices, old_prices, stats  # noqa: E402
from scripts.corebook_wider_lab import START, changed  # noqa: E402

VARIANTS = {"today: weekly, 2.5%": ("W", 0.025), "weekly, 5%": ("W", 0.05), "weekly, 7.5%": ("W", 0.075), "weekly, 10%": ("W", 0.10),
            "monthly, 2.5%": ("M", 0.025), "monthly, 5%": ("M", 0.05)}


def month_ends(index: pd.DatetimeIndex) -> pd.DatetimeIndex:
    s = pd.Series(index, index=index)
    return pd.DatetimeIndex(s.groupby(index.to_period("M")).max())


DAYS = {"W": week_ends, "M": month_ends}


def replay(px: pd.DataFrame, want: pd.DataFrame, bills: pd.Series, band: float, checks: pd.DatetimeIndex, side: float = 0.0005, fee: float = 0.0,
           capital: float = 0.0           ) -> tuple[pd.Series, float]:
    """(value per day, orders a year) as `corebook.simulate`, with a fee per order as well (T-bills are an order too)."""
    rets = px[want.columns].pct_change(fill_method=None).fillna(0.0).to_numpy()
    check = px.index.isin(checks)
    w, value, orders, out, wanted, cash = np.zeros(want.shape[1]), 1.0, 0, [], want.to_numpy(), bills.reindex(px.index).fillna(0.0).to_numpy()
    for i in range(len(px)):
        g = 1 + float(w @ rets[i]) + (1 - w.sum()) * cash[i]
        value, w = value * g, w * (1 + rets[i]) / g
        if i and check[i - 1]:
            new = next_weights(w, wanted[i - 1], band)
            moved = np.abs(new - w)
            if (n := int((moved > 1e-6).sum())):
                n += abs(new.sum() - w.sum()) > 1e-4
                value *= 1 - float(moved.sum()) * side
                value -= n * fee / capital if capital else 0.0
                orders, w = orders + n, new
        out.append(max(value, 1e-9))
    return pd.Series(out, px.index), orders / (len(px) / 252)


def main() -> None:
    old, old_bills = old_prices()
    new, new_bills = new_prices()
    periods = [(old, old_bills, START, None), (new, new_bills, "2007-06-01", "2017-12-31"), (new, new_bills, "2018-01-01", None)]
    print("Sharpe above T-bills, worst drop, orders a year: 1987–2007 | 2007–2017 | 2018–2026")
    base = None
    for name, (every, band) in VARIANTS.items():
        cells, rows = [], []
        with changed(**({"week_ends": month_ends} if every == "M" else {})):
            for px, bills, a, b in periods:
                eq, n = replay(px[a:b], targets(px)[a:b], bills[a:b], band, DAYS[every](px[a:b].index))
                s = stats(eq, bills, None, None)
                rows.append((s["sharpe"], s["worst"], n))
                cells.append(f"{s['a_year']:+.1%} {s['sharpe']:.3f} {s['worst']:.1%} {n:.0f}")
        base = base or rows
        ok = all(r[0] >= t[0] - 0.03 and r[1] >= t[1] - 0.015 and r[2] <= t[2] / 2 for r, t in zip(rows, base, strict=True))
        print(f"  {name:20}", " | ".join(cells), "" if name.startswith("today") else "PASS" if ok else "fail")
    print("\n2018–2026, a year after a fee per order, by capital")
    px, bills, a, b = periods[2]
    for name, (every, band) in VARIANTS.items():
        with changed(**({"week_ends": month_ends} if every == "M" else {})):
            want = targets(px)[a:b]
        cells = [f"${capital:,} at ${fee}: {stats(replay(px[a:b], want, bills[a:b], band, DAYS[every](px[a:b].index), fee=fee, capital=capital)[0], bills, None, None)['a_year']:+.1%}"
                 for capital in (5000, 10000, 50000) for fee in (1, 3)]
        print(f"  {name:20}", " | ".join(cells))


if __name__ == "__main__":
    main()
