"""Counter-trend, short-term: after a sharp 3-day drop the price is stretched; buy the next open for a quick bounce.

Research only: its own exit (setups.oversold_bounce.exit: fixed 1.5R target, at most 5 bars) is used by the lab.
The crypto short-term lab (2026-12-04) found it loses money after costs, so it stays disabled and is not in Settings.
"""
from __future__ import annotations

import pandas as pd

from app.config import get_param
from app.engine.setups.base import BaseSetup, unit
from app.indicators import rsi, sma
from app.models import Market


class OversoldBounce(BaseSetup):
    name = "oversold_bounce"
    entry_type = "next_open"

    def min_bars(self, market: Market) -> int:
        return 30

    def _frame(self, b: pd.DataFrame, market: Market) -> pd.DataFrame:
        p = get_param("setups.oversold_bounce", market)
        c = b["close"]
        f = pd.DataFrame(index=b.index)
        f["drop3"] = c / c.shift(3) - 1
        f["rsi3"] = rsi(c, 3)
        f["dollar_volume"] = sma(c * b["volume"], 20)
        f["sharp_drop"] = f["drop3"] <= -p["min_drop"]
        f["oversold"] = f["rsi3"] <= p["max_rsi"]
        f["liquid"] = f["dollar_volume"] >= p["min_dollar_volume"]
        f["signal"] = f["sharp_drop"] & f["oversold"] & f["liquid"]
        return f

    def _details(self, b, f, j, market):
        p = get_param("setups.oversold_bounce", market)
        drop, r = f["drop3"].iloc[j], f["rsi3"].iloc[j]
        quality = 0.5 * unit(-drop / (2 * p["min_drop"])) + 0.5 * unit((p["max_rsi"] - r) / p["max_rsi"])
        keys = ("sharp_drop", "oversold", "liquid")
        return b["close"].iloc[j], b["low"].iloc[j], quality, {k: f[k].iloc[j] for k in keys}
