"""Stop/target levels and risk-based position sizing."""
from __future__ import annotations

import math

from app.config import current_strategy, get_param
from app.models import Candidate, Market, RegimeResult, TradePlan


def compute_stop(entry: float, structure: float, atr: float, direction: str = "long") -> float:
    """Stop beyond the structure level (below the low for longs, above the high for shorts), limited to
    min..max ATR multiples of risk."""
    p = get_param("plan")
    if direction == "short":
        stop = structure * (1 + p["stop_buffer"])
        if atr > 0:
            risk = min(max(stop - entry, p["min_atr_mult"] * atr), p["max_atr_mult"] * atr)
            stop = entry + risk
        return stop
    stop = structure * (1 - p["stop_buffer"])
    if atr > 0:
        risk = min(max(entry - stop, p["min_atr_mult"] * atr), p["max_atr_mult"] * atr)
        stop = entry - risk
    return stop


def floor_qty(qty: float, market: Market) -> float:
    """What can be ordered: whole shares, or 1/1,000 of a share if the broker sells parts; coins to 6 decimals."""
    if market == "stocks":
        return math.floor(qty * 1e3) / 1e3 if get_param("account.fractional_shares") else math.floor(qty)
    return math.floor(qty * 1e6) / 1e6


def size_position(entry: float, stop: float, capital: float, risk_pct: float,
                  exposure_ceiling: float, market: Market) -> tuple[float, float, float]:
    per_unit = abs(entry - stop)
    if per_unit <= 0 or entry <= 0:
        return 0, 0.0, 0.0
    qty = capital * risk_pct / 100 / per_unit
    cap_value = min(capital * exposure_ceiling / 100, capital * get_param("plan.max_position_pct") / 100)
    qty = min(qty, cap_value / entry)
    qty = floor_qty(qty, market)
    return qty, round(qty * per_unit, 2), round(qty * entry, 2)


def effective_risk_pct(risk_pct: float, entries: str, direction: str = "long") -> float:
    """Risk per trade after the regime adjustment. Longs: reduced/no entries → × plan.reduced_risk_mult.
    Shorts: always × plan.short_risk_mult (squeeze/gap risk), and × reduced_risk_mult again in a reduced regime."""
    if direction == "short":
        eff = risk_pct * float(get_param("plan.short_risk_mult"))
        if entries == "reduced":
            eff *= float(get_param("plan.reduced_risk_mult"))
        return round(eff, 4)
    if entries in ("reduced", "no"):
        return round(risk_pct * float(get_param("plan.reduced_risk_mult")), 4)
    return risk_pct


def exposure_ceiling_for(regime: RegimeResult, direction: str) -> float:
    """Position cap (% of capital). Longs: the regime's ceiling. Shorts: mirrored — a weak market (low score) allows
    the most short exposure, a strong one the least."""
    if direction != "short":
        return regime.exposure_ceiling
    from app.engine.regime_common import classify

    return classify(100.0 - regime.score, regime.confidence)[1]


def build_plan(c: Candidate, regime: RegimeResult, capital: float, risk_pct: float
               ) -> tuple[TradePlan, dict]:
    entry = c.entry_ref
    stop = compute_stop(entry, c.structure_low, c.atr, c.direction)
    r = entry - stop  # negative for shorts: targets land below the entry
    eff = effective_risk_pct(risk_pct, regime.entries, c.direction)
    ceiling = exposure_ceiling_for(regime, c.direction)
    qty, risk_amount, value = size_position(entry, stop, capital, eff, ceiling, c.market)
    sizing = {"capital": capital, "risk_pct": risk_pct, "effective_risk_pct": eff,
              "exposure_ceiling": ceiling, "entries": regime.entries}
    return TradePlan(entry, stop, entry + 2 * r, entry + 3 * r, qty, risk_amount, value), sizing


def resize(signal: dict, settings: dict) -> dict:
    """The stored plan re-sized with the current account settings (stored plans are never rewritten)."""
    sz = signal.get("sizing") or {}
    entries = sz.get("entries", "yes")
    # a signal strategy sizes with its own risk per trade; old signals of removed setups with the account's
    rp = float(get_param("risk.per_trade_pct", signal["market"])) if current_strategy() else float(settings["risk_pct"])
    eff = effective_risk_pct(rp, entries, signal.get("direction") or "long")
    qty, risk_amount, value = size_position(float(signal["entry"]), float(signal["stop"]),
                                            float(settings["capital"]), eff,
                                            float(sz.get("exposure_ceiling", 100.0)), signal["market"])
    return {"qty": qty, "risk_amount": risk_amount, "position_value": value, "effective_risk_pct": eff,
            "capital": settings["capital"], "risk_pct": rp}
