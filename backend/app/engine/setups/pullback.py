"""Pullback to a rising EMA20/EMA50 inside an established uptrend, with a reversal candle."""
from __future__ import annotations

import pandas as pd

from app.config import get_param
from app.engine.setups.base import BaseSetup, range_pos, unit
from app.indicators import atr, ema, sma
from app.models import Market


class Pullback(BaseSetup):
    name = "pullback"
    entry_type = "buy_stop"

    def min_bars(self, market: Market) -> int:
        return 220

    def _frame(self, b: pd.DataFrame, market: Market) -> pd.DataFrame:
        p = get_param("setups.pullback", market)
        tol = p["touch_tolerance"]
        c = b["close"]
        s50, s200 = sma(c, 50), sma(c, 200)
        e20, e50 = ema(c, 20), ema(c, 50)
        f = pd.DataFrame(index=b.index)
        f["rp"] = range_pos(b)
        f["touch20"] = (b["low"] <= tol * e20) & (c >= e20)
        touch50 = (b["low"] <= tol * e50) & (c >= e50)
        f["prior_high"] = b["high"].rolling(20, min_periods=20).max().shift(1)
        f["uptrend"] = s50 > s200
        f["sma50_rising"] = s50 > s50.shift(10)
        f["above_sma200"] = c > s200
        f["ema_touch"] = f["touch20"] | touch50
        f["reversal_candle"] = (c > b["open"]) & (f["rp"] >= p["min_range_pos"])
        f["real_pullback"] = f["prior_high"] >= (1 + p["min_pullback"]) * b["low"]
        f["signal"] = (f["uptrend"] & f["sma50_rising"] & f["above_sma200"] & f["ema_touch"]
                       & f["reversal_candle"] & f["real_pullback"])
        # Optional filters (off by default): each is evaluated and listed only when enabled.
        max_pct, max_atr = p.get("max_depth_pct", 0) or 0, p.get("max_depth_atr", 0) or 0
        if max_pct > 0 or max_atr > 0:
            drop = f["prior_high"] - b["low"]
            ok = pd.Series(True, index=b.index)
            if max_pct > 0:
                ok &= drop <= max_pct * f["prior_high"]
            if max_atr > 0:
                ok &= drop <= max_atr * atr(b)
            f["not_too_deep"] = ok
            f["signal"] &= ok
        if p.get("require_close_above_sma20"):
            f["above_sma20"] = c > sma(c, 20)
            f["signal"] &= f["above_sma20"]
        return f

    def _details(self, b, f, j, market):
        p = get_param("setups.pullback", market)
        entry = b["high"].iloc[j] * (1 + get_param("plan.trigger_buffer"))
        lo = b["low"].iloc[max(0, j - p["structure_lookback"] + 1): j + 1].min()
        ph = f["prior_high"].iloc[j]
        depth = 1 - b["low"].iloc[j] / ph if ph == ph and ph > 0 else 0.0
        quality = (0.4 * unit(f["rp"].iloc[j]) + 0.3 * unit(depth / 0.15)
                   + 0.3 * (1.0 if f["touch20"].iloc[j] else 0.6))
        keys = ("uptrend", "sma50_rising", "above_sma200", "ema_touch", "reversal_candle", "real_pullback",
                "not_too_deep", "above_sma20")
        return entry, lo, quality, {k: f[k].iloc[j] for k in keys if k in f}
