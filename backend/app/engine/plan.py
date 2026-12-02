"""Stop/target levels and risk-based position sizing."""
from __future__ import annotations

import math

from app.config import get_param
from app.models import Candidate, Market, RegimeResult, TradePlan


def compute_stop(entry: float, structure_low: float, atr: float) -> float:
    p = get_param("plan")
    stop = structure_low * (1 - p["stop_buffer"])
    if atr > 0:
        risk = min(max(entry - stop, p["min_atr_mult"] * atr), p["max_atr_mult"] * atr)
        stop = entry - risk
    return stop


def size_position(entry: float, stop: float, capital: float, risk_pct: float,
                  exposure_ceiling: float, market: Market) -> tuple[float, float, float]:
    per_unit = entry - stop
    if per_unit <= 0 or entry <= 0:
        return 0, 0.0, 0.0
    qty = capital * risk_pct / 100 / per_unit
    cap_value = min(capital * exposure_ceiling / 100, capital * get_param("plan.max_position_pct") / 100)
    qty = min(qty, cap_value / entry)
    qty = math.floor(qty) if market == "stocks" else math.floor(qty * 1e6) / 1e6
    return qty, round(qty * per_unit, 2), round(qty * entry, 2)


def build_plan(c: Candidate, regime: RegimeResult, capital: float, risk_pct: float) -> TradePlan:
    entry = c.entry_ref
    stop = compute_stop(entry, c.structure_low, c.atr)
    r = entry - stop
    qty, risk_amount, value = size_position(entry, stop, capital, risk_pct, regime.exposure_ceiling,
                                            c.market)
    return TradePlan(entry, stop, entry + 2 * r, entry + 3 * r, qty, risk_amount, value)
