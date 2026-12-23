"""Indicators on a table of closes (one column per symbol). Each row uses only that day and earlier ones."""
from __future__ import annotations

import math

import numpy as np
import pandas as pd

YEAR = 252


def volatility(closes: pd.DataFrame, days: int) -> pd.DataFrame:
    """Yearly volatility of the daily returns over `days`."""
    return closes.pct_change(fill_method=None).rolling(days).std() * math.sqrt(YEAR)


def trend_score(closes: pd.DataFrame, lookbacks: tuple[int, ...]) -> pd.DataFrame:
    """Share (0..1) of the lookbacks with a positive return; NaN until the longest one has data."""
    ups = [(closes > closes.shift(n)).where(closes.shift(n).notna()).astype(float) for n in lookbacks]
    total = sum(ups[1:], ups[0])   # NaN in any lookback stays NaN
    return total / len(lookbacks)


def rsi(closes: pd.DataFrame, days: int) -> pd.DataFrame:
    """Wilder's RSI."""
    move = closes.diff()
    up = move.clip(lower=0).ewm(alpha=1 / days, adjust=False, min_periods=days).mean()
    down = (-move.clip(upper=0)).ewm(alpha=1 / days, adjust=False, min_periods=days).mean()
    return (100 * up / (up + down)).where((up + down) > 0, 50.0).where(up.notna())


def book_volatility(returns: np.ndarray, weights: np.ndarray) -> float:
    """Yearly volatility of fixed `weights` over the given daily returns (rows = days)."""
    if len(returns) < 2:
        return 0.0
    return float(np.std(returns @ weights, ddof=1) * math.sqrt(YEAR))
