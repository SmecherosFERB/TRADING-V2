"""The sleeves combined into one list of target weights; what is missing to 100% is held in T-bills."""
from __future__ import annotations

import pandas as pd

from app.engine.corebook.sleeves import SLEEVES, TREND_ASSETS

BILLS = "BIL"
SYMBOLS = (*TREND_ASSETS, BILLS)
SHARES = {"trend": 0.625, "equity": 0.375}   # 50 : 30, after the index-dip sleeve failed its test and was removed
COIN_SHARE = 0.033                           # BTC + ETH, average weight in the backtest
SIMPLE = {"SPY": 0.6, "IEF": 0.4}            # the owner's other choice: a plain mix (scripts/small_account_lab.py)
SIMPLE_BAND = 0.10                           # traded only when the split is off by this much: about one order a year
MIN_DAYS = 253                               # the longest look-back (252 days) plus one


def align(closes: dict[str, pd.Series], calendar: str = "SPY") -> pd.DataFrame:
    """One table on SPY's trading days; a symbol starts at its first price and small gaps carry the last one."""
    index = closes[calendar].dropna().index
    return pd.DataFrame({s: c.dropna().reindex(index.union(c.dropna().index)).ffill().reindex(index)
                         for s, c in closes.items()})


def with_market(weights: pd.DataFrame, market: float) -> pd.DataFrame:
    """The part of the book kept in SPY whatever the rules say (0–1, the owner's choice), and the rules for the rest."""
    if not market:
        return weights
    out = weights * (1 - market)
    out["SPY"] += market
    return out


def simple_mix(closes: pd.DataFrame) -> pd.DataFrame:
    """The same weights every day, without any rule."""
    return pd.DataFrame({c: SIMPLE.get(c, 0.0) for c in closes if c != BILLS}, index=closes.index)


def targets(closes: pd.DataFrame, shares: dict[str, float] | None = None) -> pd.DataFrame:
    """Weights per day as a share of the book (risky assets only; 1 − their sum belongs in T-bills)."""
    out = pd.DataFrame(0.0, index=closes.index, columns=[c for c in closes if c != BILLS])
    for name, share in (shares or SHARES).items():
        out = out.add(SLEEVES[name](closes) * share, fill_value=0.0)
    return out
