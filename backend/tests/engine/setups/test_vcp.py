import pytest

from app.engine.setups import SETUPS
from tests.engine.setups.helpers import vcp_series


def test_vcp_detects_three_contractions_near_pivot():
    b = vcp_series()
    c = SETUPS["vcp"].candidate(b, len(b) - 1, "X", "stocks")
    assert all(c.checks.values()), c.checks
    assert SETUPS["vcp"].signals(b, "stocks").iloc[-1]


def test_vcp_last_contraction_limit_differs_by_market():
    b = vcp_series(w3_low=0.905)  # ~9% last contraction
    assert not SETUPS["vcp"].signals(b, "stocks").iloc[-1]
    assert SETUPS["vcp"].signals(b, "crypto").iloc[-1]


def test_vcp_entry_is_buy_stop_above_pivot():
    b = vcp_series()
    c = SETUPS["vcp"].candidate(b, len(b) - 1, "X", "stocks")
    assert c.entry_type == "buy_stop"
    assert c.entry_ref == pytest.approx(b["high"].iloc[-40:].max() * 1.001)
    assert c.structure_low == b["low"].iloc[-10:].min()
