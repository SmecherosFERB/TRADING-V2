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



def _last(b):
    return SETUPS["pullback"].candidate(b, len(b) - 1, "X", "stocks")


def test_optional_rules_off_by_default():
    c = _last(pullback_series())
    assert "not_too_deep" not in c.checks and "above_sma20" not in c.checks


def test_max_depth_pct_filters_deep_pullbacks():
    from app.config import set_overrides

    b = pullback_series()  # ~5.1% below the prior 20-day high
    set_overrides({"setups.pullback.max_depth_pct": 0.20})
    assert SETUPS["pullback"].signals(b, "stocks").iloc[-1] and _last(b).checks["not_too_deep"]
    set_overrides({"setups.pullback.max_depth_pct": 0.04})
    assert not SETUPS["pullback"].signals(b, "stocks").iloc[-1] and not _last(b).checks["not_too_deep"]


def test_max_depth_atr_filters_deep_pullbacks():
    from app.config import set_overrides

    b = pullback_series()  # ~2.0 ATR below the prior 20-day high
    set_overrides({"setups.pullback.max_depth_atr": 2.5})
    assert SETUPS["pullback"].signals(b, "stocks").iloc[-1]
    set_overrides({"setups.pullback.max_depth_atr": 1.5})
    assert not SETUPS["pullback"].signals(b, "stocks").iloc[-1]


def test_close_above_sma20_only_when_required():
    from app.config import set_overrides

    b = pullback_series()  # closes below its SMA20
    assert SETUPS["pullback"].signals(b, "stocks").iloc[-1]
    set_overrides({"setups.pullback.require_close_above_sma20": True})
    assert not SETUPS["pullback"].signals(b, "stocks").iloc[-1]
    assert not _last(b).checks["above_sma20"]
