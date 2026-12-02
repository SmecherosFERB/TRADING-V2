"""Close above the 52-week high on expanding volume with a strong close."""
from __future__ import annotations

import pandas as pd

from app.config import get_param
from app.engine.setups.base import BaseSetup, lookback_52w, range_pos, unit
from app.indicators import sma
from app.models import Market


class High52(BaseSetup):
    name = "high52"
    entry_type = "next_open"

    def min_bars(self, market: Market) -> int:
        return lookback_52w(market) + 8

    def _frame(self, b: pd.DataFrame, market: Market) -> pd.DataFrame:
        p = get_param("setups.high52", market)
        lb = lookback_52w(market)
        f = pd.DataFrame(index=b.index)
        f["prior_high"] = b["high"].rolling(lb, min_periods=lb).max().shift(1)
        f["vol_ratio"] = b["volume"] / sma(b["volume"], 50)
        f["rp"] = range_pos(b)
        f["new_high"] = b["close"] > f["prior_high"]
        f["volume_expansion"] = f["vol_ratio"] > p["volume_mult"]
        f["strong_close"] = f["rp"] >= p["min_range_pos"]
        f["signal"] = f["new_high"] & f["volume_expansion"] & f["strong_close"]
        return f

    def _details(self, b, f, j, market):
        p = get_param("setups.high52", market)
        lo = b["low"].iloc[max(0, j - p["structure_lookback"] + 1): j + 1].min()
        vr = f["vol_ratio"].iloc[j]
        quality = 0.5 * unit(min(1.0, vr / 3) if vr == vr else 0.0) + 0.5 * unit(f["rp"].iloc[j])
        checks = {k: f[k].iloc[j] for k in ("new_high", "volume_expansion", "strong_close")}
        return b["close"].iloc[j], lo, quality, checks
