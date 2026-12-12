"""Your real trading costs (design: docs/superpowers/specs/2026-12-12-upgrade-program-design.md, U5).

- `costs.<market>`: commissions + slippage per round trip, as a share of the traded value (as before).
- `costs.fx_pct`: currency conversion on stock trades (e.g. lei/euro → USD), paid going in and coming out — added
  twice to the stock cost everywhere the app simulates or tracks trades.
- `costs.per_order_usd`: a fixed broker fee per stock order. It depends on the position's size, so it can't live in
  R-based history; each BUY's plan shows it in money and as a share of that position.
"""
from __future__ import annotations

from app.config import get_param


def cost_of(market: str) -> float:
    """Round-trip cost as a share of the traded value, currency conversion included."""
    base = float(get_param(f"costs.{market}"))
    if market == "stocks":
        base += 2 * float(get_param("costs.fx_pct") or 0) / 100
    return base


def order_costs(market: str, position_value: float) -> dict:
    """A position's round-trip costs: broker fees (2 orders), currency conversion and commissions/slippage."""
    value = max(0.0, float(position_value))
    fees = 2 * float(get_param("costs.per_order_usd") or 0) if market == "stocks" else 0.0
    fx = 2 * float(get_param("costs.fx_pct") or 0) / 100 * value if market == "stocks" else 0.0
    trading = float(get_param(f"costs.{market}")) * value
    total = fees + fx + trading
    return {"fees_usd": round(fees, 2), "fx_usd": round(fx, 2), "trading_usd": round(trading, 2),
            "total_usd": round(total, 2), "total_pct": round(total / value * 100, 3) if value else None}
