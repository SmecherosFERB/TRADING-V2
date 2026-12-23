"""Minimum fees per order: what they cost, and the wider band that saves most of it."""
from app.engine.corebook.fees import yearly


def test_the_cost_of_a_minimum_fee_depends_on_the_account():
    f = yearly(1.0, 2.5, 9000)
    assert f["orders"] == 214 and f["usd"] == 214 and f["pct"] == 2.38
    assert f["wide"] == {"band_pct": 10.0, "orders": 45, "usd": 45, "pct": 0.5}
    assert yearly(1.0, 10, 9000)["wide"] is None
    assert yearly(1.0, 2.5, 0)["pct"] is None
