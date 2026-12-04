"""SHORT: in a downtrend, a rally into EMA20/EMA50 from below fails with a bearish candle."""
from __future__ import annotations

import pandas as pd

from app.config import get_param
from app.engine.setups.base import BaseSetup, range_pos, unit
from app.indicators import ema, sma
from app.models import Market


class FailedRally(BaseSetup):
    name = "failed_rally"
    entry_type = "buy_stop"  # a stop order: for a short it sells below the signal day's low
    direction = "short"

    def min_bars(self, market: Market) -> int:
        return 220

    def _frame(self, b: pd.DataFrame, market: Market) -> pd.DataFrame:
        p = get_param("setups.failed_rally", market)
        tol = p["touch_tolerance"]
        c = b["close"]
        s50, s200 = sma(c, 50), sma(c, 200)
        e20, e50 = ema(c, 20), ema(c, 50)
        f = pd.DataFrame(index=b.index)
        f["rp"] = range_pos(b)
        f["downtrend"] = s50 < s200
        f["sma50_falling"] = s50 < s50.shift(10)
        f["below_sma200"] = c < s200
        f["touch20"] = (b["high"] >= tol * e20) & (c < e20)
        f["ema_touch"] = f["touch20"] | ((b["high"] >= tol * e50) & (c < e50))
        f["bearish_candle"] = (c < b["open"]) & (f["rp"] <= p["max_range_pos"])
        prior_low = b["low"].rolling(20, min_periods=20).min().shift(1)
        f["prior_low"] = prior_low
        f["real_rally"] = b["high"] >= (1 + p["min_rally"]) * prior_low
        f["signal"] = (f["downtrend"] & f["sma50_falling"] & f["below_sma200"] & f["ema_touch"]
                       & f["bearish_candle"] & f["real_rally"])
        return f

    def _details(self, b, f, j, market):
        p = get_param("setups.failed_rally", market)
        entry = b["low"].iloc[j] * (1 - get_param("plan.trigger_buffer"))
        hi = b["high"].iloc[max(0, j - p["structure_lookback"] + 1): j + 1].max()
        pl = f["prior_low"].iloc[j]
        rally = b["high"].iloc[j] / pl - 1 if pl == pl and pl > 0 else 0.0
        quality = (0.4 * unit(1 - f["rp"].iloc[j]) + 0.3 * unit(rally / 0.15)
                   + 0.3 * (1.0 if f["touch20"].iloc[j] else 0.6))
        keys = ("downtrend", "sma50_falling", "below_sma200", "ema_touch", "bearish_candle", "real_rally")
        return entry, hi, quality, {k: f[k].iloc[j] for k in keys}
