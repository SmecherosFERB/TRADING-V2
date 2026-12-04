"""SHORT: close below the prior 52-week low on volume, weak close, in a downtrend."""
from __future__ import annotations

import pandas as pd

from app.config import get_param
from app.engine.setups.base import BaseSetup, lookback_52w, range_pos, unit
from app.indicators import sma
from app.models import Market


class Breakdown(BaseSetup):
    name = "breakdown"
    entry_type = "next_open"
    direction = "short"

    def min_bars(self, market: Market) -> int:
        return lookback_52w(market) + 8

    def _frame(self, b: pd.DataFrame, market: Market) -> pd.DataFrame:
        p = get_param("setups.breakdown", market)
        lb = lookback_52w(market)
        c = b["close"]
        f = pd.DataFrame(index=b.index)
        f["prior_low"] = b["low"].rolling(lb, min_periods=lb).min().shift(1)
        f["vol_ratio"] = b["volume"] / sma(b["volume"], 50)
        f["rp"] = range_pos(b)
        f["new_low"] = c < f["prior_low"]
        f["volume_expansion"] = f["vol_ratio"] > p["volume_mult"]
        f["weak_close"] = f["rp"] <= p["max_range_pos"]
        f["downtrend"] = sma(c, 50) < sma(c, 200)
        f["signal"] = f["new_low"] & f["volume_expansion"] & f["weak_close"] & f["downtrend"]
        return f

    def _details(self, b, f, j, market):
        p = get_param("setups.breakdown", market)
        hi = b["high"].iloc[max(0, j - p["structure_lookback"] + 1): j + 1].max()
        vr = f["vol_ratio"].iloc[j]
        quality = 0.5 * unit(min(1.0, vr / 3) if vr == vr else 0.0) + 0.5 * unit(1 - f["rp"].iloc[j])
        checks = {k: f[k].iloc[j] for k in ("new_low", "volume_expansion", "weak_close", "downtrend")}
        return b["close"].iloc[j], hi, quality, checks
