"""Volatility contraction pattern (Minervini): trend template + 3 shrinking contractions near pivot."""
from __future__ import annotations

import pandas as pd

from app.config import get_param
from app.engine.setups.base import BaseSetup, trend_template, unit
from app.indicators import sma
from app.models import Market


def _depth(b: pd.DataFrame, n: int) -> pd.Series:
    hi = b["high"].rolling(n, min_periods=n).max()
    lo = b["low"].rolling(n, min_periods=n).min()
    return (hi - lo) / hi


class VCP(BaseSetup):
    name = "vcp"
    entry_type = "buy_stop"

    def min_bars(self, market: Market) -> int:
        return 260

    def _frame(self, b: pd.DataFrame, market: Market) -> pd.DataFrame:
        p = get_param("setups.vcp", market)
        n = p["base_bars"]  # 40 = 15 + 15 + 10
        f = pd.DataFrame(index=b.index)
        f["d1"] = _depth(b, 15).shift(25)
        f["d2"] = _depth(b, 15).shift(10)
        f["d3"] = _depth(b, 10)
        f["pivot"] = b["high"].rolling(n, min_periods=n).max()
        f["vol10"], f["vol50"] = sma(b["volume"], 10), sma(b["volume"], 50)
        f["trend_template"] = trend_template(b, market)
        f["contractions"] = (f["d1"] > f["d2"]) & (f["d2"] > f["d3"])
        f["tight_last"] = f["d3"] <= p["max_last_contraction"]
        f["near_pivot"] = (b["close"] >= (1 - p["max_below_pivot"]) * f["pivot"]) & (b["close"] < f["pivot"])
        f["volume_dry_up"] = f["vol10"] < f["vol50"]
        f["signal"] = (f["trend_template"] & f["contractions"] & f["tight_last"] & f["near_pivot"]
                       & f["volume_dry_up"])
        return f

    def _details(self, b, f, j, market):
        p = get_param("setups.vcp", market)
        pivot = f["pivot"].iloc[j]
        entry = pivot * (1 + get_param("plan.trigger_buffer"))
        lo = b["low"].iloc[max(0, j - p["structure_lookback"] + 1): j + 1].min()
        limit = p["max_last_contraction"]
        gap = 1 - b["close"].iloc[j] / pivot if pivot == pivot and pivot > 0 else 1.0
        v10, v50 = f["vol10"].iloc[j], f["vol50"].iloc[j]
        dry = 1 - v10 / v50 if v50 == v50 and v50 > 0 else 0.0
        d3 = f["d3"].iloc[j]
        quality = (0.5 * unit(1 - d3 / limit if d3 == d3 else 0.0)
                   + 0.25 * unit(1 - gap / p["max_below_pivot"]) + 0.25 * unit(dry))
        keys = ("trend_template", "contractions", "tight_last", "near_pivot", "volume_dry_up")
        return entry, lo, quality, {k: f[k].iloc[j] for k in keys}
