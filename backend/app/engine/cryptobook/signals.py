"""One coin: nine Donchian trend models, from 5 days to a year."""
from __future__ import annotations

import numpy as np
import pandas as pd

LOOKBACKS = (5, 10, 20, 30, 60, 90, 150, 250, 360)


def donchian_state(close: np.ndarray, n: int) -> np.ndarray:
    """1 while in: entered at a close equal to the n-day high, left at a close at or under a stop that only rises
    (the middle of the channel, as known the day before)."""
    s = pd.Series(close)
    high, low = s.rolling(n).max().to_numpy(), s.rolling(n).min().to_numpy()
    mid = (high + low) / 2
    out, held, stop = np.zeros(len(close)), False, 0.0
    for i in range(len(close)):
        if np.isnan(mid[i]):
            continue
        if held and close[i] <= stop:
            held = False
        elif not held and close[i] >= high[i]:
            held, stop = True, mid[i]
        if held:
            stop = max(stop, mid[i])
            out[i] = 1.0
    return out


def trend_strength(close: pd.Series, lookbacks: tuple[int, ...] = LOOKBACKS) -> pd.Series:
    """Share of the models that are in, 0 to 1 (a model without enough history counts as out)."""
    c = close.dropna()
    states = sum(donchian_state(c.to_numpy(), n) for n in lookbacks) / len(lookbacks)
    return pd.Series(states, c.index).reindex(close.index)
