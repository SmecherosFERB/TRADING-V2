"""The sleeves combined into one list of target weights, with the rest in T-bills."""
from __future__ import annotations

import pandas as pd

from app.engine.corebook.sleeves import SLEEVES

BILLS = "BIL"
SHARES = {"trend": 0.50, "equity": 0.30, "dip": 0.20}


def shares_of(kept: list[str]) -> dict[str, float]:
    """The fixed shares of the kept sleeves, scaled to 100%."""
    total = sum(SHARES[s] for s in kept)
    return {s: SHARES[s] / total for s in kept}


def align(closes: dict[str, pd.Series], calendar: str = "SPY") -> pd.DataFrame:
    """One table on SPY's trading days; a symbol starts at its first price and small gaps carry the last one."""
    index = closes[calendar].dropna().index
    return pd.DataFrame({s: c.dropna().reindex(index.union(c.dropna().index)).ffill().reindex(index)
                         for s, c in closes.items()})


def targets(closes: pd.DataFrame, shares: dict[str, float]) -> pd.DataFrame:
    """Weights per day as a share of the book (risky assets only; 1 − their sum belongs in T-bills)."""
    out = pd.DataFrame(0.0, index=closes.index, columns=[c for c in closes if c != BILLS])
    for name, share in shares.items():
        out = out.add(SLEEVES[name](closes) * share, fill_value=0.0)
    return out
