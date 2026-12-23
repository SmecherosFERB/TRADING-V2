"""The backtest: decided at a close, traded at the next one, costs on every unit traded, idle money in T-bills."""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from app.engine.corebook.sleeves import week_ends

BAND = 0.025   # a smaller weight change is not traded, unless it opens or closes the position


@dataclass(frozen=True)
class Result:
    equity: pd.Series      # starts at 1.0
    held: pd.DataFrame     # weights after each day's trades
    turnover: pd.Series    # traded value ÷ equity, per day


def next_weights(now: np.ndarray, target: np.ndarray, band: float = BAND) -> np.ndarray:
    """The weights to trade to: small changes are left alone, entries and exits always happen, never more than 100%."""
    small = (np.abs(target - now) < band) & (target > 0) & (now > 1e-9)
    w = np.where(small, now, target)
    return w / w.sum() if w.sum() > 1 else w


def simulate(closes: pd.DataFrame, targets: pd.DataFrame, cost: dict[str, float], bill_return: pd.Series,
             band: float = BAND, checks: pd.DatetimeIndex | None = None) -> Result:
    """Trades at the close of the day after each check, as the app does; between checks the holdings drift. `checks`: the days it
    decides on, the last of each week when left out. `cost`: symbol → cost per unit of traded value. `bill_return`: daily T-bill return on idle money."""
    cols = list(targets.columns)
    rets = closes[cols].pct_change(fill_method=None).fillna(0.0).to_numpy()
    want = targets.to_numpy()
    fee = np.array([cost[c] for c in cols])
    bills = bill_return.reindex(closes.index).fillna(0.0).to_numpy()
    check = closes.index.isin(week_ends(closes.index) if checks is None else checks)
    w, value = np.zeros(len(cols)), 1.0
    eq, held, turn = np.empty(len(closes)), np.empty((len(closes), len(cols))), np.zeros(len(closes))
    for i in range(len(closes)):
        growth = 1 + float(w @ rets[i]) + (1 - w.sum()) * bills[i]
        value *= growth
        w = w * (1 + rets[i]) / growth
        if i and check[i - 1]:
            new = next_weights(w, want[i - 1], band)
            traded = np.abs(new - w)
            value *= 1 - float(traded @ fee)
            turn[i], w = traded.sum(), new
        eq[i], held[i] = value, w
    ix = closes.index
    return Result(pd.Series(eq, ix), pd.DataFrame(held, ix, cols), pd.Series(turn, ix))
