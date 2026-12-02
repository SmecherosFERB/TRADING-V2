import numpy as np
import pandas as pd

from app.indicators import ema
from tests.factories import make_bars


def random_walk(n=600, seed=1, drift=0.0008, vol=0.02, freq="B"):
    rng = np.random.default_rng(seed)
    rets = rng.normal(drift, vol, n)
    closes = 100 * np.cumprod(1 + rets)
    volumes = rng.uniform(5e5, 3e6, n)
    return make_bars(list(closes), list(volumes), freq=freq)


def breakout_series(volume_mult=2.0):
    closes = [100 + np.sin(i / 5) for i in range(260)]
    closes.append(105.0)
    vols = [1e6] * 260 + [1e6 * volume_mult]
    return make_bars(closes, vols)


def pullback_series():
    closes = [100 * 1.004**i for i in range(250)]
    for _ in range(5):
        closes.append(closes[-1] * 0.988)
    b = make_bars(closes + [closes[-1]])
    e = ema(b["close"].iloc[:-1], 20).iloc[-1]
    i = b.index[-1]
    b.loc[i, ["open", "low", "close", "high"]] = [e * 0.998, e * 0.995, e * 1.004, e * 1.008]
    return b
