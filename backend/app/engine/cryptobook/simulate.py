"""Backtest of a weight table on a changing universe: decided at a close, traded at the next one."""
from __future__ import annotations

import numpy as np
import pandas as pd

BAND = 0.20   # a size change under 20% of the target is not traded unless the trend signal itself changed


def simulate(closes: pd.DataFrame, target: pd.DataFrame, signal: pd.DataFrame, cost: float, bills: pd.Series,
             band: float = BAND) -> pd.DataFrame:
    """Daily `equity`, `turnover` and `invested`. `signal`: a change of it always trades; `bills`: T-bill daily return."""
    rets = closes.pct_change(fill_method=None).fillna(0.0).to_numpy()
    want, sig = target.to_numpy(), signal.fillna(0.0).to_numpy()
    cash_ret = bills.reindex(closes.index).fillna(0.0).to_numpy()
    n = len(closes)
    w, value = np.zeros(want.shape[1]), 1.0
    out = np.ones((n, 3)) * [1.0, 0.0, 0.0]
    for i in range(1, n):
        growth = 1 + float(w @ rets[i]) + (1 - w.sum()) * cash_ret[i]
        value *= growth
        w = w * (1 + rets[i]) / growth
        t = want[i - 1]
        changed = sig[i - 1] != sig[i - 2] if i > 1 else np.ones_like(t, dtype=bool)
        new = np.where((t > 0) & (w > 0) & ~changed & (np.abs(t - w) < band * t), w, t)
        if new.sum() > 1:
            new = new / new.sum()
        traded = np.abs(new - w).sum()
        value *= 1 - traded * cost
        w = new
        out[i] = value, traded, w.sum()
    return pd.DataFrame(out, closes.index, ["equity", "turnover", "invested"])
