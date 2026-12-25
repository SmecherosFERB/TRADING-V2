"""What to expect: a starting sum and a monthly deposit, in thousands of futures made of pieces of the last forty years.

The assumptions were fixed before the first output (docs/superpowers/specs/2026-12-23-new-edges-program.md, "What to expect"):
monthly returns above T-bills of the Core book, a plain 60/40 and SPY since June 1987 (`scripts/expect_data.py`), a quarter of the average gain
taken away from each, whole twelve-month pieces, the same ones for all, and T-bills paying what they paid over the last year.
"""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

import numpy as np

HISTORY = Path(__file__).resolve().parents[1] / "research" / "monthly_excess.json"
RUNS, PIECE, KEPT = 4000, 12, 0.75
BILLS = 0.035                    # a year, when the app has no T-bill prices yet


@lru_cache(maxsize=1)
def history() -> dict:
    h = json.loads(HISTORY.read_text(encoding="utf-8"))
    ex = {k: np.array(h[k]) for k in ("core", "mix", "spy")}
    return {"from": h["from"], "to": h["to"], **{k: v - (1 - KEPT) * v.mean() for k, v in ex.items()}}


@lru_cache(maxsize=8)
def futures(years: int, name: str) -> np.ndarray:
    """Returns above T-bills, one row per future; the same months of history for every name."""
    x = history()[name]
    first = np.random.default_rng(1987).integers(0, len(x) - PIECE + 1, size=(RUNS, years))
    return x[(first[:, :, None] + np.arange(PIECE)).reshape(RUNS, years * PIECE)]


def _grow(returns: np.ndarray, start: float, monthly: float, fees: float = 0.0) -> np.ndarray:
    """The money at the end; a deposit arrives at the start of a month, and the month's `fees` go out with it."""
    value = np.full(len(returns), float(start))
    for month in returns.T:
        value = np.maximum(value + monthly - fees, 0.0) * (1 + month)
    return value


def _worst_drop(returns: np.ndarray) -> np.ndarray:
    curve = np.cumprod(1 + returns, axis=1)
    return (curve / np.maximum.accumulate(np.maximum(curve, 1.0), axis=1) - 1).min(axis=1)


def expect(start: float, monthly: float, years: int, bills_year: float, kept: float = 0.0, fee: float = 0.0, plan_orders: float = 0.0) -> dict:
    """`kept`: the part of the plan that always stays in SPY (0–1), set back to that part every month.
    `fee`: per order, `plan_orders`: how many the plan asks for in a year; the mix asks for one, and with SPY for one more at each deposit."""
    rate, paid = (1 + bills_year) ** (1 / 12) - 1, start + monthly * 12 * years
    out = {"years": years, "paid": round(paid, 2), "bills_pct": round(bills_year * 100, 2), "from": history()["from"], "to": history()["to"],
           "bills": round(float(_grow(np.full((1, years * PIECE), rate), start, monthly)[0]), 2)}
    core, spy = futures(years, "core"), futures(years, "spy")
    deposits = 12 if monthly else 0
    lines = {"plan": (core * (1 - kept) + spy * kept, plan_orders * (1 - kept) + deposits * kept), "mix": (futures(years, "mix"), 1 + deposits), "spy": (spy, deposits)}
    for name, (above, orders) in lines.items():
        r = above + rate
        value, drop = _grow(r, start, monthly, fee * orders / 12), _worst_drop(r)
        bad, middle, good = (round(float(v), 2) for v in np.percentile(value, [10, 50, 90]))
        out[name] = {"bad": bad, "middle": middle, "good": good, "lose": round(float((value < paid).mean()), 3),
                     "drop": round(float(np.median(drop)), 3), "drop_bad": round(float(np.percentile(drop, 10)), 3)}
    return out
