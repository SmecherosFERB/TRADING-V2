from app.engine.setups import SETUPS
from tests.engine.setups.helpers import breakout_series


def test_high52_fires_on_breakout_with_volume():
    assert SETUPS["high52"].signals(breakout_series(2.0), "stocks").iloc[-1]


def test_high52_needs_volume():
    assert not SETUPS["high52"].signals(breakout_series(1.0), "stocks").iloc[-1]


def test_high52_candidate_next_open():
    b = breakout_series(2.0)
    c = SETUPS["high52"].candidate(b, len(b) - 1, "X", "stocks")
    assert c.entry_type == "next_open"
    assert c.entry_ref == b["close"].iloc[-1]
    assert c.structure_low == b["low"].iloc[-10:].min()
    assert c.checks["volume_expansion"] and c.checks["new_high"]
