"""The portfolio: equal slots, each filled by the coin's trend strength and scaled to the same volatility."""
from __future__ import annotations

import math

import pandas as pd

from app.engine.cryptobook.signals import trend_strength

TARGET_VOL, VOL_DAYS, MAX_SCALE = 0.25, 90, 2.0


def vol_size(closes: pd.DataFrame) -> pd.DataFrame:
    """min(200%, 25% ÷ the coin's 90-day volatility)."""
    vol = closes.pct_change(fill_method=None).rolling(VOL_DAYS).std() * math.sqrt(365)
    return (TARGET_VOL / vol).clip(upper=MAX_SCALE)


def strengths(closes: pd.DataFrame) -> pd.DataFrame:
    return pd.DataFrame({c: trend_strength(closes[c]) for c in closes})


def weights(strength: pd.DataFrame, size: pd.DataFrame, members: pd.DataFrame, slots: int) -> pd.DataFrame:
    """Target weight per day. Never above 100% in total: the book doesn't borrow."""
    w = (strength * size).where(members, 0.0).fillna(0.0) / slots
    total = w.sum(axis=1)
    return w.div(total.where(total > 1, 1.0), axis=0)
