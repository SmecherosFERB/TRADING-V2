"""What a broker's minimum fee per order costs the Core book in a year, and what trading less would save.

Orders a year counted on 2018–2026, T-bills included (scripts/corebook_orders_lab.py, round 13 of the new-edges program).
"""
from __future__ import annotations

import numpy as np

from app.config import get_param

ORDERS = {2.5: 213, 5.0: 125, 7.5: 94, 10.0: 72}      # smallest traded change, % of the book → orders a year
WIDE = 10.0
MOST = 1.5      # % a year of the book: the whole account still beat SPY when three times the usual costs took 1.7% a year


def yearly(fee: float, band_pct: float, budget: float) -> dict:
    """Orders and fees a year, in money and as a share of the book; `wide` is the same with the widest tested band."""
    def at(band: float) -> dict:
        n = float(np.interp(band, list(ORDERS), list(ORDERS.values())))
        return {"orders": round(n), "usd": round(n * fee, 2), "pct": round(n * fee / budget * 100, 2) if budget else None}

    return {"per_order": fee, "band_pct": band_pct, **at(band_pct), "wide": None if band_pct >= WIDE else {"band_pct": WIDE, **at(WIDE)}}


def yours(capital: float) -> dict | None:
    """`yearly` for the settings and the capital of this account; None without a fee or without the Core book."""
    fee, cb = float(get_param("costs.per_order_usd") or 0), get_param("strategies.core_book")
    return yearly(fee, float(cb["band_pct"]), capital * cb["capital_pct"] / 100) if fee and cb["enabled"] else None
