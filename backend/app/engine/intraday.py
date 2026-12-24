"""Intraday momentum on an index ETF (Zarattini, Aziz & Barbon 2024, "Beat the Market").

On most days the price wanders inside a "noise area": as far from the open as it usually is at that minute (average of
the last 14 days, widened by the overnight gap). Outside it, the move tends to go on until the close. So every half hour
from 10:00 to 15:30 New York: long above the area and above the day's VWAP, short below both, otherwise flat; always flat
at the close. The size aims at 2% daily volatility and never exceeds `max_size`.

Bars: 1-minute, New York time, regular session only, columns open high low close volume; a bar is named by its first
minute, so at 10:00 the newest finished bar is 09:59.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import time

import numpy as np
import pandas as pd

DAYS = 14                       # sessions that define "usual"
ENOUGH = 10                     # of them must have prices
TARGET_VOL = 0.02               # a day
OPEN, CLOSE = 9 * 60 + 30, 16 * 60
DECISIONS = tuple(range(10 * 60, 15 * 60 + 31, 30))    # minutes after midnight


@dataclass(frozen=True)
class Levels:
    """What the price is compared with at one decision."""
    upper: float
    lower: float
    vwap: float

    def position(self, price: float) -> int:
        if price > max(self.upper, self.vwap):
            return 1
        return -1 if price < min(self.lower, self.vwap) else 0


def minute_of(index: pd.DatetimeIndex) -> np.ndarray:
    return index.hour.to_numpy() * 60 + index.minute.to_numpy()


def session(bars: pd.DataFrame) -> pd.DataFrame:
    """Only the regular session, 09:30 to 15:59."""
    return bars.between_time(time(9, 30), time(15, 59))


def price_at(day: pd.DataFrame, minute: int) -> float | None:
    """The last trade before `minute`."""
    seen = day["close"].to_numpy()[minute_of(day.index) < minute]
    return float(seen[-1]) if len(seen) else None


def usual_move(past: list[pd.DataFrame], minute: int) -> float:
    """Average distance from the open at `minute` over the last sessions. A session whose first prices are missing is left out:
    one hole in the data must not silence the next 14 days."""
    seen = [(price_at(d, minute), float(d["open"].iloc[0])) for d in past]
    moves = [abs(p / first - 1) for p, first in seen if p is not None]
    if len(moves) < min(len(past), ENOUGH):
        raise ValueError(f"only {len(moves)} of {len(past)} past sessions have a price")
    return float(np.mean(moves))


def vwap(day: pd.DataFrame, minute: int) -> float:
    d = day[minute_of(day.index) < minute]
    typical, volume = (d["high"] + d["low"] + d["close"]) / 3, d["volume"]
    total = float(volume.sum())
    return float((typical * volume).sum() / total) if total else float(typical.mean())


def levels(day: pd.DataFrame, last_close: float, past: list[pd.DataFrame], minute: int) -> Levels:
    first, move = float(day["open"].iloc[0]), usual_move(past, minute)
    return Levels(max(first, last_close) * (1 + move), min(first, last_close) * (1 - move), vwap(day, minute))


def size(closes: list[float], max_size: float) -> float:
    """2% ÷ the volatility of the last 14 daily returns, as a multiple of capital."""
    r = np.diff(closes) / np.asarray(closes[:-1])
    vol = float(np.std(r[-DAYS:], ddof=1))
    return min(max_size, TARGET_VOL / vol) if vol > 0 else max_size
