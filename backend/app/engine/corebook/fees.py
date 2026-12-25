"""What a broker's minimum fee per order costs the Core book in a year, and what trading less would save.

Orders a year counted on 2018–2026, T-bills included (scripts/corebook_orders_lab.py, round 13 of the new-edges program).
`against_the_simple_mix`: scripts/small_account_lab.py, "Which account is too small for the plan?" in the same document.
"""
from __future__ import annotations

import numpy as np

from app.config import get_param

ORDERS = {2.5: 213, 5.0: 125, 7.5: 94, 10.0: 72}      # smallest traded change, % of the book → orders a year
WIDE = 10.0
PERIODS = ("1987–2007", "2007–2017", "2018–2026")
BOOK = {2.5: ((0.102, 163), (0.068, 212), (0.069, 213)), 10.0: ((0.093, 51), (0.064, 68), (0.068, 72))}      # band → (a year before the fee, orders a year)
MIX = ((0.099, 2), (0.073, 2), (0.087, 2))                       # 60% US stocks, 40% medium US bonds, set back once a year
DROPS = {"book": (-0.169, -0.119, -0.152), "mix": (-0.238, -0.300, -0.213)}      # worst falls before the fee; coins left out of both
MOST = 1.5      # % a year of the book: the whole account still beat SPY when three times the usual costs took 1.7% a year


def yearly(fee: float, band_pct: float, budget: float) -> dict:
    """Orders and fees a year, in money and as a share of the book; `wide` is the same with the widest tested band."""
    def at(band: float) -> dict:
        n = float(np.interp(band, list(ORDERS), list(ORDERS.values())))
        return {"orders": round(n), "usd": round(n * fee, 2), "pct": round(n * fee / budget * 100, 2) if budget else None}

    return {"per_order": fee, "band_pct": band_pct, **at(band_pct), "wide": None if band_pct >= WIDE else {"band_pct": WIDE, **at(WIDE)}}


def against_the_simple_mix(fee: float, band_pct: float, budget: float) -> list[dict]:
    """Per period: what the Core book and a plain 60/40 made a year after this fee, with the worst fall of each. The nearer of the two tested bands."""
    def after(year: float, orders: int) -> float:
        return round((1 + year) * max(0.0, 1 - fee * orders / budget / 252) ** 252 - 1, 4)

    book = BOOK[min(BOOK, key=lambda b: abs(b - band_pct))]
    return [{"period": p, "book": after(*book[i]), "mix": after(*MIX[i]), "book_drop": DROPS["book"][i], "mix_drop": DROPS["mix"][i]}
            for i, p in enumerate(PERIODS)] if budget else []


def yours(capital: float) -> dict | None:
    """`yearly` for the settings and the capital of this account; None without a fee or without the Core book."""
    fee, cb = float(get_param("costs.per_order_usd") or 0), get_param("strategies.core_book")
    if not fee or not cb["enabled"]:
        return None
    band, budget = float(cb["band_pct"]), capital * cb["capital_pct"] / 100
    return {**yearly(fee, band, budget), "mix": against_the_simple_mix(fee, band, budget)}
