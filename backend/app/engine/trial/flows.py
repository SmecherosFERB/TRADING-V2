"""Rebalancing flows (Harvey, Mazzoleni & Melone, NBER 33554): balanced funds must sell what has risen, on known days.

Simulated 60/40 funds in SPY and IEF say how far the real ones have drifted. The position is held from one close to the
next: above zero long stocks and short bonds, below zero the reverse.
"""
from __future__ import annotations

import numpy as np
import pandas as pd


def drift(stock: pd.Series, bond: pd.Series, delta: float | None, target: float = 0.6, end: pd.Series | None = None) -> pd.Series:
    """How far a fund's stock share is from its target at each close, before it trades that close. `delta` rebalances
    when the drift reaches it (0 = every day); with None the fund rebalances on the days marked in `end`."""
    w, out = target, np.empty(len(stock))
    last = None if end is None else end.to_numpy(bool)
    for i, (s, b) in enumerate(zip(stock.to_numpy(float), bond.to_numpy(float), strict=True)):
        up = w * (1 + s)
        w = up / (up + (1 - w) * (1 + b))
        out[i] = w - target
        if last[i] if delta is None else abs(out[i]) >= delta:
            w = target
    return pd.Series(out, stock.index)


def month_place(index: pd.DatetimeIndex, calendar: pd.DatetimeIndex | None = None) -> tuple[pd.Series, pd.Series]:
    """(trading days left in the month counting the day itself: 1 = last; trading day of the month: 1 = first).
    Live, `calendar` must reach the end of the current month: the prices don't."""
    cal = index if calendar is None else calendar.union(index)
    s, month = pd.Series(1, cal), cal.to_period("M")
    left, first = s[::-1].groupby(month[::-1]).cumsum()[::-1], s.groupby(month).cumsum()
    return left.reindex(index), first.reindex(index)


def flow_position(stock: pd.Series, bond: pd.Series, days: int = 5, top: float = 0.025, target: float = 0.6,
                  calendar: pd.DatetimeIndex | None = None) -> pd.Series:
    """The position at each close, −1 to 1, from the daily returns of the two funds."""
    left, first = month_place(stock.index, calendar)
    grid = [round(x * 0.001, 4) for x in range(int(round(top * 1000)) + 1)]
    threshold = sum(drift(stock, bond, d, target) for d in grid) / len(grid)
    monthly = drift(stock, bond, None, target, left == 1)
    ends = (-np.sign(monthly)).where(left <= days, 0.0)
    four = np.sign(monthly.where(left == 4)).ffill()               # four trading days before the month's end
    ends = ends.where(first != 1, four).fillna(0.0)
    return ((-threshold / 0.015 + ends) / 2).clip(-1, 1)
