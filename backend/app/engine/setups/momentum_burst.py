"""Stockbee-style momentum burst: big up day on expanding volume out of a tight base."""
from __future__ import annotations

import pandas as pd

from app.config import get_param
from app.engine.setups.base import BaseSetup, range_pos, unit
from app.indicators import sma
from app.models import Market


class MomentumBurst(BaseSetup):
    name = "momentum_burst"
    entry_type = "next_open"

    def min_bars(self, market: Market) -> int:
        return 60

    def _threshold(self, b: pd.DataFrame, market: Market) -> pd.Series:
        base = float(get_param("setups.momentum_burst.min_return", market))
        if market != "crypto":
            return pd.Series(base, index=b.index)
        med = b["close"].pct_change().abs().rolling(100, min_periods=20).median().shift(1)
        return (2 * med).clip(lower=base).fillna(base)

    def _frame(self, b: pd.DataFrame, market: Market) -> pd.DataFrame:
        p = get_param("setups.momentum_burst", market)
        c, v = b["close"], b["volume"]
        f = pd.DataFrame(index=b.index)
        f["ret"] = c.pct_change()
        f["threshold"] = self._threshold(b, market)
        f["vsma20"] = sma(v, 20)
        prior = c.shift(1)
        f["base_range"] = prior.rolling(10, min_periods=10).max() / prior.rolling(10, min_periods=10).min() - 1
        f["rp"] = range_pos(b)
        f["big_move"] = f["ret"] >= f["threshold"]
        f["volume_expansion"] = (v > v.shift(1)) & (v > f["vsma20"])
        f["tight_base"] = f["base_range"] <= p["base_max_range"]
        f["strong_close"] = f["rp"] >= p["min_range_pos"]
        f["signal"] = f["big_move"] & f["volume_expansion"] & f["tight_base"] & f["strong_close"]
        return f

    def _details(self, b, f, j, market):
        ret, th = f["ret"].iloc[j], f["threshold"].iloc[j]
        vs = f["vsma20"].iloc[j]
        vr = b["volume"].iloc[j] / vs if vs == vs and vs > 0 else 0.0
        quality = 0.5 * unit(ret / (2 * th) if ret == ret else 0.0) + 0.5 * unit(vr / 3)
        keys = ("big_move", "volume_expansion", "tight_base", "strong_close")
        return b["close"].iloc[j], b["low"].iloc[j], quality, {k: f[k].iloc[j] for k in keys}
