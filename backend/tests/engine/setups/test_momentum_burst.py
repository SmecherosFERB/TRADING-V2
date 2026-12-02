from app.engine.setups import SETUPS
from tests.engine.setups.helpers import burst_series, volatile_crypto_burst


def test_momentum_burst_after_tight_base():
    assert SETUPS["momentum_burst"].signals(burst_series(0.06, 0.05), "stocks").iloc[-1]


def test_momentum_burst_rejects_loose_base():
    assert not SETUPS["momentum_burst"].signals(burst_series(0.20, 0.05), "stocks").iloc[-1]


def test_momentum_burst_crypto_threshold_scales_with_volatility():
    s = SETUPS["momentum_burst"]
    assert not s.signals(volatile_crypto_burst(0.07), "crypto").iloc[-1]
    assert s.signals(volatile_crypto_burst(0.11), "crypto").iloc[-1]


def test_momentum_burst_candidate():
    b = burst_series()
    c = SETUPS["momentum_burst"].candidate(b, len(b) - 1, "X", "stocks")
    assert c.entry_type == "next_open"
    assert c.structure_low == b["low"].iloc[-1]
    assert c.checks["big_move"] and c.checks["tight_base"]
