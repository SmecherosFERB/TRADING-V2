"""What a broker's minimum fee per order costs the Core book in a year, and what trading less would save.

Orders a year counted on 2018–2026, T-bills included (scripts/corebook_orders_lab.py, round 13 of the new-edges program).
"""
from __future__ import annotations

import numpy as np

ORDERS = {2.5: 213, 5.0: 125, 7.5: 94, 10.0: 72}      # smallest traded change, % of the book → orders a year
WIDE = 10.0


def yearly(fee: float, band_pct: float, budget: float) -> dict:
    """Orders and fees a year, in money and as a share of the book; `wide` is the same with the widest tested band."""
    def at(band: float) -> dict:
        n = float(np.interp(band, list(ORDERS), list(ORDERS.values())))
        return {"orders": round(n), "usd": round(n * fee, 2), "pct": round(n * fee / budget * 100, 2) if budget else None}

    return {"per_order": fee, "band_pct": band_pct, **at(band_pct), "wide": None if band_pct >= WIDE else {"band_pct": WIDE, **at(WIDE)}}
