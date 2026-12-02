import pytest

from app.indicators import atr, ema, sma
from tests.factories import make_bars


def test_sma_ema_atr_basic():
    b = make_bars([10, 11, 12, 13, 14])
    assert sma(b.close, 5).iloc[-1] == pytest.approx(12.0)
    assert ema(b.close, 2).iloc[-1] > sma(b.close, 2).iloc[-1] - 1e-9
    assert atr(b, 3).iloc[-1] > 0


def test_sma_is_nan_until_window_full():
    b = make_bars([1, 2, 3])
    assert sma(b.close, 5).isna().all()
