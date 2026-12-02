"""Test helpers: synthetic OHLCV bars."""
from __future__ import annotations

import numpy as np
import pandas as pd


def make_bars(
    closes: list[float],
    volumes: list[float] | float = 1e6,
    start: str = "2020-01-01",
    spread: float = 0.01,
    freq: str = "B",
) -> pd.DataFrame:
    closes = [float(c) for c in closes]
    idx = pd.date_range(start, periods=len(closes), freq=freq, name="date")
    opens = [closes[0]] + closes[:-1]
    o = np.array(opens)
    c = np.array(closes)
    high = np.maximum(o, c) * (1 + spread)
    low = np.minimum(o, c) * (1 - spread)
    vol = np.full(len(c), float(volumes)) if np.isscalar(volumes) else np.array(volumes, float)
    return pd.DataFrame({"open": o, "high": high, "low": low, "close": c, "volume": vol}, index=idx)
