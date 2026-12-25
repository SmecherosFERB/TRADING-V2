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
# worst falls after the fee, by the fee as a share of the book; the mix trades so little that its falls hardly change. Coins left out of both
AT = (0, 0.00005, 0.0001, 0.0002, 0.0003, 0.0005, 0.001, 0.002)
FALLS = {2.5: ((-0.169, -0.172, -0.174, -0.179, -0.188, -0.240, -0.762, -0.990), (-0.119, -0.128, -0.138, -0.162, -0.185, -0.391, -0.788, -0.977),
               (-0.152, -0.159, -0.165, -0.186, -0.219, -0.369, -0.738, -0.960)),
         10.0: ((-0.186, -0.186, -0.187, -0.189, -0.190, -0.193, -0.203, -0.402), (-0.135, -0.139, -0.144, -0.154, -0.164, -0.183, -0.229, -0.560),
                (-0.157, -0.159, -0.161, -0.166, -0.170, -0.179, -0.236, -0.523))}
MIX_FALLS = (-0.238, -0.300, -0.213)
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

    band = min(BOOK, key=lambda b: abs(b - band_pct))
    return [{"period": p, "book": after(*BOOK[band][i]), "mix": after(*MIX[i]),
             "book_drop": round(float(np.interp(fee / budget, AT, FALLS[band][i])), 3), "mix_drop": MIX_FALLS[i]}
            for i, p in enumerate(PERIODS)] if budget else []


def yours(capital: float) -> dict | None:
    """`yearly` for the settings and the capital of this account; None without a fee or without the Core book."""
    fee, cb = float(get_param("costs.per_order_usd") or 0), get_param("strategies.core_book")
    if not fee or not cb["enabled"]:
        return None
    band, budget = float(cb["band_pct"]), capital * cb["capital_pct"] / 100
    if cb["rules"] == "simple":
        return {"per_order": fee, "band_pct": 10.0, "orders": 1, "usd": fee, "pct": round(fee / budget * 100, 2) if budget else None, "wide": None, "simple": True}
    return {**yearly(fee, band, budget), "mix": against_the_simple_mix(fee, band, budget)}
