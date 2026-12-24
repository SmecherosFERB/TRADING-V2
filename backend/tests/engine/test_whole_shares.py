"""Whole shares only: what the list asks for is what the rounding worked out, whatever the price."""
import pytest

from app.alpaca_portfolios import plan_orders


@pytest.mark.parametrize("n", [1, 7, 24, 350])
def test_t_bills_keep_every_share_that_was_worked_out(n):
    short = []
    for cents in range(9000, 13000, 7):
        price = cents / 100
        want = [{"key": "core_book", "symbol": s, "market": "stocks", "amount": k * p, "close": p, "rebalanced_on": "2026-12-18", "band_usd": 0.0}
                for s, k, p in (("SPY", 8, 142.2), ("VNQ", 52, 32.16), ("BIL", n, price))]
        orders, _ = plan_orders(want, {}, {}, whole=True)
        got = {o["symbol"]: o["delta"] for o in orders}
        if got.get("BIL") != n:
            short.append((price, got.get("BIL")))
    assert short == []


def test_too_little_money_for_one_more_share_never_buys_it():
    want = [{"key": "core_book", "symbol": "BIL", "market": "stocks", "amount": 2 * 91.28 - 0.01, "close": 91.28, "rebalanced_on": "2026-12-18"}]
    assert plan_orders(want, {}, {}, whole=True)[0][0]["delta"] == 1
