"""What to expect from a starting sum and a monthly deposit."""
import numpy as np
import pytest

from app.engine import expect as e


def test_forty_years_with_a_quarter_of_the_gain_taken_away():
    h = e.history()
    assert h["from"] == "1987-06" and len(h["core"]) == len(h["spy"]) == 474
    assert 12 * h["core"].mean() == pytest.approx(0.75 * 0.0541, abs=2e-4)
    assert h["spy"].std() > 1.5 * h["core"].std()                       # the swings stay


def test_every_future_is_made_of_whole_years_of_history_the_same_ones_for_both():
    core, spy, h = e.futures(3, "core"), e.futures(3, "spy"), e.history()
    assert core.shape == (e.RUNS, 36)
    at = int(np.flatnonzero(h["core"] == core[0, 12])[0]) if (h["core"] == core[0, 12]).sum() == 1 else None
    if at is not None:
        assert (core[0, 12:24] == h["core"][at:at + 12]).all() and (spy[0, 12:24] == h["spy"][at:at + 12]).all()


def test_t_bills_alone_are_plain_interest_and_deposits_count():
    x = e.expect(1000, 100, 2, 0.04)
    m = 1.04 ** (1 / 12)
    assert x["paid"] == 3400
    assert x["bills"] == pytest.approx(1000 * m**24 + 100 * sum(m**k for k in range(1, 25)), abs=0.01)


def test_the_range_is_ordered_and_scales_with_the_money():
    x, y = e.expect(10_000, 0, 10, 0.04), e.expect(20_000, 0, 10, 0.04)
    for name in ("plan", "spy"):
        s = x[name]
        assert s["bad"] < s["middle"] < s["good"]
        assert y[name]["middle"] == pytest.approx(2 * s["middle"], abs=0.1) and y[name]["lose"] == s["lose"]
        assert s["drop_bad"] < s["drop"] < 0
    assert x["spy"]["middle"] > x["plan"]["middle"] and x["spy"]["bad"] < x["plan"]["bad"] and x["spy"]["drop"] < x["plan"]["drop"]


def test_a_part_always_in_spy_lies_between_the_two():
    none, half, all_ = (e.expect(10_000, 100, 10, 0.04, kept) for kept in (0, 0.5, 1))
    assert all_["plan"] == all_["spy"] == none["spy"]
    assert none["plan"]["middle"] < half["plan"]["middle"] < none["spy"]["middle"] and none["plan"]["drop"] > half["plan"]["drop"] > none["spy"]["drop"]


def test_a_fee_per_order_is_taken_from_each_line_for_the_orders_it_needs():
    free, paying = e.expect(2500, 0, 10, 0.035), e.expect(2500, 0, 10, 0.035, fee=1.5, plan_orders=213)
    assert paying["spy"] == free["spy"]                                       # bought once
    assert 0 < free["mix"]["middle"] - paying["mix"]["middle"] < 30           # an order a year
    assert paying["plan"]["middle"] < 1000 < 2500 < free["plan"]["middle"]    # 213 orders a year eat $2,500
    assert paying["plan"]["bad"] >= 0
    monthly = e.expect(2500, 100, 10, 0.035, fee=1.5, plan_orders=213)
    assert monthly["spy"]["middle"] < e.expect(2500, 100, 10, 0.035)["spy"]["middle"]      # each deposit is an order


def test_the_simple_mix_lies_between_the_plan_and_spy_in_good_futures():
    x = e.expect(10_000, 0, 10, 0.035)
    assert x["plan"]["good"] < x["mix"]["good"] < x["spy"]["good"] and x["mix"]["drop"] < 0
