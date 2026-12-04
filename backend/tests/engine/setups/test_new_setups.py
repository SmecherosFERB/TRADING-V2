import pytest

from app.engine.pipeline import enabled_setups
from app.engine.setups import SETUPS
from tests.engine.setups.helpers import (
    breakdown_series,
    failed_rally_series,
    gap_up_series,
    random_walk,
)


def last(name, b):
    return SETUPS[name].candidate(b, len(b) - 1, "X", "stocks")


def test_breakdown_fires_and_is_short():
    b = breakdown_series()
    assert SETUPS["breakdown"].signals(b, "stocks").iloc[-1]
    c = last("breakdown", b)
    assert c.direction == "short" and c.entry_type == "next_open" and all(c.checks.values()), c.checks
    assert c.structure_low == pytest.approx(b["high"].iloc[-10:].max())


def test_failed_rally_fires_with_sell_stop_below_low():
    b = failed_rally_series()
    assert SETUPS["failed_rally"].signals(b, "stocks").iloc[-1]
    c = last("failed_rally", b)
    assert c.direction == "short" and c.entry_type == "buy_stop" and all(c.checks.values()), c.checks
    assert c.entry_ref == pytest.approx(b["low"].iloc[-1] * (1 - 0.001))
    assert c.structure_low == pytest.approx(b["high"].iloc[-3:].max())


def test_gap_up_fires_on_big_gap_with_volume():
    b = gap_up_series()
    assert SETUPS["gap_up"].signals(b, "stocks").iloc[-1]
    c = last("gap_up", b)
    assert c.direction == "long" and c.entry_type == "buy_stop" and all(c.checks.values()), c.checks
    assert c.entry_ref == pytest.approx(b["high"].iloc[-1] * 1.001) and c.structure_low == pytest.approx(b["low"].iloc[-1])


def test_gap_up_needs_gap_and_volume():
    assert not SETUPS["gap_up"].signals(gap_up_series(gap=0.05), "stocks").iloc[-1]
    assert not SETUPS["gap_up"].signals(gap_up_series(volume_mult=2.0), "stocks").iloc[-1]


def test_shorts_do_not_fire_in_uptrend():
    up = random_walk(600, seed=5, drift=0.003, vol=0.01)
    assert not SETUPS["breakdown"].signals(up, "stocks").any()
    assert not SETUPS["failed_rally"].signals(up, "stocks").any()


def test_new_setups_disabled_by_default():
    assert not {"breakdown", "failed_rally", "gap_up"} & set(enabled_setups())
