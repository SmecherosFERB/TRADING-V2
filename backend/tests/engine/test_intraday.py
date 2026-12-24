"""Intraday momentum (new-edges program, 2026-12-23): the rules, and the fast backtest against the live code."""
import numpy as np
import pandas as pd
import pytest

from app.engine import intraday as it
from scripts.intraday_lab import backtest


def bars(days=24, seed=3, vol=0.0006):
    rng = np.random.default_rng(seed)
    out, price = [], 400.0
    for d in pd.bdate_range("2025-03-10", periods=days):
        price *= 1 + rng.normal(0, 0.004)                      # overnight gap
        ix = pd.date_range(d + pd.Timedelta(hours=9, minutes=30), periods=390, freq="min", tz="America/New_York")
        close = price * np.cumprod(1 + rng.normal(rng.normal(0, 1e-5), vol, 390))
        first = np.r_[price, close[:-1]]
        out.append(pd.DataFrame({"open": first, "high": np.maximum(first, close) * 1.0001, "low": np.minimum(first, close) * 0.9999,
                                 "close": close, "volume": rng.integers(1000, 9000, 390).astype(float)}, ix))
        price = close[-1]
    return pd.concat(out)


def test_positions():
    lv = it.Levels(upper=101, lower=99, vwap=100.5)
    assert [lv.position(p) for p in (101.5, 100.9, 98.5)] == [1, 0, -1]
    assert it.Levels(101, 99, 102).position(101.5) == 0          # above the area but under VWAP


def test_only_what_was_known_at_the_minute_counts():
    b = bars(16)
    days = [d for _, d in b.groupby(b.index.date)]
    today, past, last = days[-1], days[-15:-1], float(days[-2]["close"].iloc[-1])
    full = it.levels(today, last, past, 11 * 60)
    cut = it.levels(today[it.minute_of(today.index) < 11 * 60], last, past, 11 * 60)
    assert full == cut
    assert it.price_at(today, 600) == today["close"].iloc[29]     # at 10:00 the newest bar is 09:59


def test_the_fast_backtest_is_the_live_rule():
    b = bars()
    days = [d for _, d in b.groupby(b.index.date)]
    fast = backtest(b, max_size=1.5, cost=0.0001)
    closes = [float(d["close"].iloc[-1]) for d in days]
    for i in range(it.DAYS + 1, len(days)):
        d, k = days[i], it.size(closes[i - it.DAYS - 1:i], 1.5)
        shares, held, cash = k / float(d["open"].iloc[0]), 0, 0.0
        for m in it.DECISIONS:
            want = it.levels(d, closes[i - 1], days[i - it.DAYS:i], m).position(it.price_at(d, m))
            fill = float(d["open"].iloc[m - it.OPEN])
            cash -= (want - held) * shares * fill + abs(want - held) * shares * fill * 0.0001
            held = want
        cash += held * shares * closes[i] - abs(held) * shares * closes[i] * 0.0001
        assert fast["ret"].iloc[i - it.DAYS - 1] == pytest.approx(cash, abs=1e-12)
    assert (fast["trades"] > 0).any()


def test_a_hole_in_one_past_session_is_left_out():
    def day(d, start, price):
        ix = pd.date_range(f"2026-03-{d:02d} {start}", periods=60, freq="min", tz="America/New_York")
        return pd.DataFrame({"open": 100.0, "high": price, "low": 100.0, "close": price, "volume": 1.0}, ix)
    whole = [day(d, "09:30", 101.0) for d in range(2, 15)]
    assert it.usual_move([*whole, day(16, "12:00", 130.0)], 600) == pytest.approx(0.01)
    with pytest.raises(ValueError, match="only 9 of 14"):
        it.usual_move([*whole[:9], *[day(16, "12:00", 130.0)] * 5], 600)
