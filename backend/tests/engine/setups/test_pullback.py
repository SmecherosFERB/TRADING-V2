import pytest

from app.engine.setups import SETUPS
from tests.engine.setups.helpers import pullback_series


def test_pullback_fires_on_touch_of_ema20_in_uptrend():
    b = pullback_series()
    c = SETUPS["pullback"].candidate(b, len(b) - 1, "X", "stocks")
    assert all(c.checks.values()), c.checks
    assert SETUPS["pullback"].signals(b, "stocks").iloc[-1]


def test_pullback_entry_is_buy_stop_above_high():
    b = pullback_series()
    c = SETUPS["pullback"].candidate(b, len(b) - 1, "X", "stocks")
    assert c.entry_type == "buy_stop"
    assert c.entry_ref == pytest.approx(b["high"].iloc[-1] * 1.001)
    assert c.structure_low == b["low"].iloc[-3:].min()


def test_pullback_not_in_downtrend():
    b = pullback_series()
    b = b.iloc[::-1].copy()
    b.index = pullback_series().index
    assert not SETUPS["pullback"].signals(b, "stocks").iloc[-1]
