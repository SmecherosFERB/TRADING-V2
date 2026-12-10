"""Break & retest (design: docs/superpowers/specs/2026-12-10-break-retest-design.md).

LONG: a close breaks above the highest high of the prior 50 bars on volume; 2–15 bars later price comes back to that
level for the first time, holds it (closes back above) and closes strong. Entry: buy stop above the retest bar.
SHORT: the exact mirror (break below the 50-bar low, retest from below, sell stop under the retest bar).
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from app.config import get_param
from app.engine.setups.base import BaseSetup, range_pos, unit
from app.indicators import sma
from app.models import Market

CHECKS = ("broke_out", "moved_away", "retest_touch", "holds_level", "no_failure", "first_retest", "trend", "retest_candle")


class BreakRetest(BaseSetup):
    name = "break_retest"
    entry_type = "buy_stop"  # longs: buy above the retest bar's high; shorts: sell below its low
    direction = "long"

    def min_bars(self, market: Market) -> int:
        return 220

    def _frame(self, b: pd.DataFrame, market: Market) -> pd.DataFrame:
        p = get_param("setups.break_retest", market)
        lb, short = int(p["level_lookback"]), self.direction == "short"
        s = -1.0 if short else 1.0  # mirror: every "above" becomes "below"
        c, hi, lo = b["close"].to_numpy(float), b["high"].to_numpy(float), b["low"].to_numpy(float)
        near = hi if short else lo  # the side of each bar that comes back to the level on the retest
        far = lo if short else hi   # the side that moves away from the level after the break
        rp = range_pos(b).to_numpy(float)
        strong = (1 - rp) if short else rp  # close position in the direction of the trade
        s200 = sma(b["close"], 200).to_numpy(float)
        vol_ratio = (b["volume"] / sma(b["volume"], 50)).to_numpy(float)
        level = (b["low"].rolling(lb, min_periods=lb).min() if short else b["high"].rolling(lb, min_periods=lb).max()).shift(1).to_numpy(float)
        with np.errstate(invalid="ignore"):
            trend = (c < s200) if short else (c > s200)
            brk = (s * (c - level * (1 + s * p["min_break"])) >= 0) & (vol_ratio >= p["volume_mult"]) & (strong >= 0.5) & trend
        n = len(b)
        out = {k: np.zeros(n, bool) for k in CHECKS}
        lvl, kbar, bvr = np.full(n, np.nan), np.full(n, -1), np.full(n, np.nan)
        lo_w, hi_w = int(p["retest_min"]), int(p["retest_max"])
        for i in range(n):
            k = next((j for j in range(i - lo_w, max(-1, i - hi_w - 1), -1) if j >= 0 and brk[j]), None)
            if k is None:
                continue
            L = level[k]
            between = slice(k + 1, i)
            touch_at = L * (1 + s * p["touch_tol"])  # a bar touches when its near side reaches within tol of L
            out["broke_out"][i] = True
            extreme = np.min(far[between]) if short else np.max(far[between])
            out["moved_away"][i] = s * (extreme - L * (1 + s * p["min_away"])) >= 0
            out["retest_touch"][i] = s * (near[i] - touch_at) <= 0
            out["holds_level"][i] = s * (c[i] - L) >= 0 and s * (near[i] - L * (1 - s * p["max_pierce"])) >= 0
            out["no_failure"][i] = bool(np.all(s * (c[between] - L * (1 - s * p["max_fail"])) >= 0))
            out["first_retest"][i] = not bool(np.any(s * (near[between] - touch_at) <= 0))
            out["trend"][i] = bool(trend[i])
            out["retest_candle"][i] = strong[i] >= 0.5
            lvl[i], kbar[i], bvr[i] = L, k, vol_ratio[k]
        f = pd.DataFrame(out, index=b.index)
        f["level"], f["break_bar"], f["break_vol_ratio"], f["strong"] = lvl, kbar, bvr, strong
        f["signal"] = f[list(CHECKS)].all(axis=1)
        return f

    def _details(self, b, f, j, market):
        p = get_param("setups.break_retest", market)
        buf = get_param("plan.trigger_buffer")
        w = slice(max(0, j - p["structure_lookback"] + 1), j + 1)
        if self.direction == "short":
            entry, structure = b["low"].iloc[j] * (1 - buf), b["high"].iloc[w].max()
            gap = b["high"].iloc[j] / f["level"].iloc[j] - 1 if f["level"].iloc[j] == f["level"].iloc[j] else 1.0
        else:
            entry, structure = b["high"].iloc[j] * (1 + buf), b["low"].iloc[w].min()
            gap = b["low"].iloc[j] / f["level"].iloc[j] - 1 if f["level"].iloc[j] == f["level"].iloc[j] else 1.0
        vr = f["break_vol_ratio"].iloc[j]
        quality = (0.4 * unit(vr / 3 if vr == vr else 0.0) + 0.3 * unit(f["strong"].iloc[j])
                   + 0.3 * unit(1 - abs(gap) / 0.03))
        return entry, structure, quality, {k: f[k].iloc[j] for k in CHECKS}


class BreakRetestShort(BreakRetest):
    name = "break_retest_short"
    direction = "short"
