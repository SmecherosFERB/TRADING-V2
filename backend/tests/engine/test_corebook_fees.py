"""Minimum fees per order: what they cost, and the wider band that saves most of it."""
import pytest

from app.engine.corebook.fees import against_the_simple_mix, yearly


def test_the_cost_of_a_minimum_fee_depends_on_the_account():
    f = yearly(1.0, 2.5, 9000)
    assert f["orders"] == 213 and f["usd"] == 213 and f["pct"] == 2.37
    assert f["wide"] == {"band_pct": 10.0, "orders": 72, "usd": 72, "pct": 0.8}
    assert yearly(1.0, 10, 9000)["wide"] is None
    assert yearly(1.0, 2.5, 0)["pct"] is None


def test_the_plan_next_to_a_plain_60_40_after_the_same_fee():
    """The figures of scripts/small_account_lab.py at $1 on $10,000 (0.010% of the book per order)."""
    rows = against_the_simple_mix(1.0, 2.5, 10_000)
    near = lambda *x: pytest.approx(x, abs=0.0015)      # the lab's inputs are kept with one decimal  # noqa: E731
    assert [r["book"] for r in rows] == near(0.084, 0.045, 0.047)
    assert [r["mix"] for r in rows] == near(0.099, 0.073, 0.087)
    assert [r["book"] for r in against_the_simple_mix(1.0, 10, 10_000)] == near(0.087, 0.057, 0.061)
    assert [r["book_drop"] for r in rows] == [-0.174, -0.138, -0.165]
    assert against_the_simple_mix(1.0, 2.5, 2_000)[1]["book_drop"] == -0.391         # a fee that eats the book deepens its fall too
    assert against_the_simple_mix(1.0, 2.5, 0) == []
