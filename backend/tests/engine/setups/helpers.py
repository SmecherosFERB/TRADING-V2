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


def vcp_series(w3_low=0.95):
    closes = [100 * 1.004**i for i in range(260)]
    P = closes[-1]
    w1 = list(np.linspace(P, 0.82 * P, 8)) + list(np.linspace(0.84 * P, 0.92 * P, 7))
    w2 = list(np.linspace(0.92 * P, 0.87 * P, 7)) + list(np.linspace(0.89 * P, 0.96 * P, 8))
    w3 = [0.96, w3_low, 0.965, 0.955, 0.97, 0.96, 0.975, 0.962, 0.968, 0.97]
    closes += w1 + w2 + [x * P for x in w3]
    vols = [1e6] * 260 + [1.5e6] * 15 + [1e6] * 15 + [0.5e6] * 10
    return make_bars(closes, vols)


def burst_series(base_range=0.06, move=0.05, n_trend=80):
    closes = [100 * 1.002**i for i in range(n_trend)]
    top = closes[-1]
    for k in range(10):
        closes.append(top * (1 + (base_range if k % 2 else 0.0)))
    closes.append(closes[-1] * (1 + move))
    vols = [1e6] * (len(closes) - 1) + [2e6]
    return make_bars(closes, vols)


def volatile_crypto_burst(move):
    closes = [100.0]
    for i in range(110):
        closes.append(closes[-1] * (1.05 if i % 2 else 0.95))
    top = closes[-1]
    for k in range(10):
        closes.append(top * (1.01 if k % 2 else 1.0))
    closes.append(closes[-1] * (1 + move))
    vols = [1e6] * (len(closes) - 1) + [3e6]
    return make_bars(closes, vols, freq="D")


def lookahead_bars(name, market):
    """Bars on which the named setup fires at least once, with history after the signal."""
    freq = "B" if market == "stocks" else "D"
    heads = {"vcp": vcp_series, "breakdown": lambda: breakdown_series(420), "gap_up": gap_up_series,
             "oversold_bounce": oversold_series, "break_retest": lambda: break_retest_series()[0],
             "break_retest_short": lambda: mirror(break_retest_series()[0])}
    if name in heads:
        head = heads[name]()
        tail = random_walk(120, seed=5, drift=0.001, vol=0.02, freq=freq)
        scale = head["close"].iloc[-1] / tail["open"].iloc[0]
        tail = tail * [scale, scale, scale, scale, 1.0]
        b = pd.concat([head, tail], ignore_index=True)
        b.index = pd.date_range("2020-01-01", periods=len(b), freq=freq, name="date")
        return b
    return random_walk(700, seed=1, drift=0.002, vol=0.03, freq=freq)


def breakdown_series(n=300):
    closes = [100 * 0.997**i for i in range(n)]
    closes.append(closes[-1] * 0.95)  # breaks the 52-week low, closes near the day's low
    vols = [1e6] * n + [2.5e6]
    return make_bars(closes, vols)


def failed_rally_series():
    closes = [100 * 0.996**i for i in range(250)]
    for _ in range(5):
        closes.append(closes[-1] * 1.012)
    b = make_bars(closes + [closes[-1]])
    e = ema(b["close"].iloc[:-1], 20).iloc[-1]
    i = b.index[-1]
    b.loc[i, ["open", "high", "low", "close"]] = [e * 1.002, e * 1.005, e * 0.992, e * 0.996]
    return b


def gap_up_series(gap=0.10, volume_mult=4.0):
    closes = [100 + np.sin(i / 7) for i in range(260)]
    b = make_bars(closes + [closes[-1]], [1e6] * 260 + [1e6 * volume_mult])
    prev = b["close"].iloc[-2]
    i = b.index[-1]
    o = prev * (1 + gap)
    b.loc[i, ["open", "high", "low", "close"]] = [o, o * 1.045, o * 0.99, o * 1.035]
    return b


def oversold_series():
    closes = [100.0] * 400 + [95.0, 88.0, 80.0]  # −20% in 3 days on ~$500M a day
    return make_bars(closes, 5e6)


def break_retest_series(retest_close=121.8, break_volume=2e6, extra_touch=False):
    """Uptrend, a 50-bar range under ~119, a break to 122 on volume, a move to 126, then the first pullback to the old
    high that holds (the last bar). `extra_touch` adds an earlier touch, so the last bar is no longer the first retest."""
    closes = list(np.linspace(80, 116, 220)) + [114 + 2 * np.sin(i / 3) for i in range(50)]
    closes += [122.0, 123.5, 125.0, 126.0, 125.5, 124.0]
    closes += [119.0, 123.0] if extra_touch else [123.0]  # 119: its low reaches within 1% of the level
    vols = [1e6] * 270 + [break_volume] + [1e6] * (len(closes) - 271)
    b = make_bars(closes + [retest_close], vols + [1e6])
    level = b["high"].iloc[220:270].max()
    i = b.index[-1]
    b.loc[i, ["open", "high", "low", "close"]] = [121.5, max(122.2, retest_close * 1.002), level * 1.002, retest_close]
    return b, level


def mirror(b: pd.DataFrame, around: float = 150.0) -> pd.DataFrame:
    """The same chart upside down: a long setup's bars become the short setup's bars."""
    m = b.copy()
    m["open"], m["close"] = 2 * around - b["open"], 2 * around - b["close"]
    m["high"], m["low"] = 2 * around - b["low"], 2 * around - b["high"]
    return m
