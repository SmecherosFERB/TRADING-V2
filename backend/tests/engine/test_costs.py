"""Your real costs (design 2026-12-12, U5)."""
import pytest

from app.config import set_overrides
from app.engine.costs import cost_of, order_costs


def test_currency_conversion_is_added_twice_to_stock_trades_only():
    assert cost_of("stocks") == pytest.approx(0.001) and cost_of("crypto") == pytest.approx(0.002)
    set_overrides({"costs.fx_pct": 0.25})
    try:
        assert cost_of("stocks") == pytest.approx(0.001 + 2 * 0.0025)        # in and out of USD
        assert cost_of("crypto") == pytest.approx(0.002)
    finally:
        set_overrides({})


def test_a_buys_round_trip_costs_in_money_and_as_a_share_of_the_position():
    set_overrides({"costs.fx_pct": 0.25, "costs.per_order_usd": 2.0})
    try:
        c = order_costs("stocks", position_value=1000.0)
        assert c["fees_usd"] == 4.0 and c["fx_usd"] == pytest.approx(5.0) and c["trading_usd"] == pytest.approx(1.0)
        assert c["total_usd"] == pytest.approx(10.0) and c["total_pct"] == pytest.approx(1.0)
        assert order_costs("crypto", 1000.0)["fees_usd"] == 0.0               # exchange fees are in the crypto cost
    finally:
        set_overrides({})
