"""The sleeves: closes → target weights per day (a share of the sleeve; what is missing to 1 is T-bills).

A row is a decision made at that day's close. Weekly sleeves decide on the last trading day of the week and keep the
decision until the next one.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from app.engine.corebook.indicators import book_volatility, rsi, trend_score, volatility

TREND_ASSETS = ("SPY", "EFA", "EEM", "TLT", "IEF", "GLD", "DBC", "VNQ", "BTC", "ETH")
COINS = ("BTC", "ETH")
LOOKBACKS = (21, 63, 126, 252)


def week_ends(index: pd.DatetimeIndex) -> pd.DatetimeIndex:
    s = pd.Series(index, index=index)
    return pd.DatetimeIndex(s.groupby(index.to_period("W-SUN")).max())


def _weekly(daily: pd.DataFrame) -> pd.DataFrame:
    """Keep each week's last row until the next week's."""
    return daily.loc[week_ends(daily.index)].reindex(daily.index).ffill().fillna(0.0)


def trend(closes: pd.DataFrame, asset_vol: float = 0.15, book_vol: float = 0.12, cap: float = 0.30,
          vol_days: int = 63) -> pd.DataFrame:
    px = closes[[s for s in TREND_ASSETS if s in closes]]
    raw = (trend_score(px, LOOKBACKS) * (asset_vol / volatility(px, vol_days)).clip(upper=1.0)).fillna(0.0)
    rets = px.pct_change(fill_method=None).fillna(0.0).to_numpy()
    out = pd.DataFrame(0.0, index=px.index, columns=px.columns)
    for day in week_ends(px.index):
        i = px.index.get_loc(day)
        w = raw.iloc[i].to_numpy()
        if w.sum() <= 0:
            continue
        vol = book_volatility(rets[max(0, i - vol_days + 1): i + 1], w)
        k = min(1 / w.sum(), book_vol / vol if vol > 0 else np.inf)
        out.iloc[i] = np.minimum(w * k, cap)
    return _weekly(out)


def equity(closes: pd.DataFrame, target_vol: float = 0.15, vol_days: int = 21, sma_days: int = 200) -> pd.DataFrame:
    px = closes[["SPY"]]
    w = (target_vol / volatility(px, vol_days)).clip(upper=1.0)
    sma = px.rolling(sma_days).mean()
    return _weekly(w.where(px > sma, w / 2).where(sma.notna(), 0.0).fillna(0.0))


def dip(closes: pd.DataFrame, rsi_below: float = 10, sma_days: int = 200, exit_days: int = 5) -> pd.DataFrame:
    px = closes[[s for s in ("SPY", "QQQ") if s in closes]]
    buy = (rsi(px, 2) < rsi_below) & (px > px.rolling(sma_days).mean())
    sell = px > px.rolling(exit_days).mean()
    state = pd.DataFrame(np.nan, index=px.index, columns=px.columns).mask(sell, 0.0).mask(buy & ~sell, 1.0)
    return state.ffill().fillna(0.0) / 2


SLEEVES = {"trend": trend, "equity": equity, "dip": dip}
