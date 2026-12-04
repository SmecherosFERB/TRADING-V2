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


def test_rsi_wilder():
    import pandas as pd

    from app.indicators import rsi

    up = pd.Series([float(i) for i in range(1, 30)])
    assert rsi(up, 3).iloc[-1] == 100.0
    down = pd.Series([float(30 - i) for i in range(30)])
    assert rsi(down, 3).iloc[-1] == 0.0
    flat_then_drop = pd.Series([10.0] * 10 + [9.0, 8.0, 7.0])
    assert rsi(flat_then_drop, 3).iloc[-1] < 15
