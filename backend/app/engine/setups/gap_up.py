"""News gap (long): a big gap up on very high volume that holds into the close — usually earnings or major news."""
from __future__ import annotations

import pandas as pd

from app.config import get_param
from app.engine.setups.base import BaseSetup, range_pos, unit
from app.indicators import sma
from app.models import Market


class GapUp(BaseSetup):
    name = "gap_up"
    entry_type = "buy_stop"

    def min_bars(self, market: Market) -> int:
        return 60

    def _frame(self, b: pd.DataFrame, market: Market) -> pd.DataFrame:
        p = get_param("setups.gap_up", market)
        f = pd.DataFrame(index=b.index)
        f["gap"] = b["open"] / b["close"].shift(1) - 1
        f["vol_ratio"] = b["volume"] / sma(b["volume"], 50).shift(1)
        f["rp"] = range_pos(b)
        f["big_gap"] = f["gap"] >= p["min_gap"]
        f["volume_surge"] = f["vol_ratio"] >= p["volume_mult"]
        f["holds_gap"] = f["rp"] >= p["min_range_pos"]
        f["signal"] = f["big_gap"] & f["volume_surge"] & f["holds_gap"]
        return f

    def _details(self, b, f, j, market):
        entry = b["high"].iloc[j] * (1 + get_param("plan.trigger_buffer"))
        vr, gap = f["vol_ratio"].iloc[j], f["gap"].iloc[j]
        quality = (0.4 * unit(min(1.0, vr / 6) if vr == vr else 0.0) + 0.3 * unit(gap / 0.2)
                   + 0.3 * unit(f["rp"].iloc[j]))
        return entry, b["low"].iloc[j], quality, {k: f[k].iloc[j] for k in ("big_gap", "volume_surge", "holds_gap")}
