"""Setup detector framework. Detectors are vectorised: signal at bar i uses only rows <= i."""
from __future__ import annotations

import math

import pandas as pd

from app.config import get_param
from app.indicators import atr, sma
from app.models import Candidate, EntryType, Market


def clean(bars: pd.DataFrame) -> pd.DataFrame:
    b = bars.dropna(subset=["open", "high", "low", "close"])
    return b[b["close"] > 0]


def lookback_52w(market: Market) -> int:
    return int(get_param("setups.lookback_52w", market))


def range_pos(b: pd.DataFrame) -> pd.Series:
    rng = b["high"] - b["low"]
    return ((b["close"] - b["low"]) / rng).where(rng > 0, 0.0)


def trend_template(bars: pd.DataFrame, market: Market) -> pd.Series:
    c = bars["close"]
    s50, s150, s200 = sma(c, 50), sma(c, 150), sma(c, 200)
    lb = lookback_52w(market)
    low_52 = bars["low"].rolling(lb, min_periods=200).min()
    high_52 = bars["high"].rolling(lb, min_periods=200).max()
    return (
        (c > s50) & (s50 > s150) & (s150 > s200) & (s200 > s200.shift(21))
        & (c >= 1.25 * low_52) & (c >= 0.75 * high_52)
    ).fillna(False).astype(bool)


def unit(x: float) -> float:
    if x is None or (isinstance(x, float) and math.isnan(x)):
        return 0.0
    return max(0.0, min(1.0, float(x)))


class BaseSetup:
    name: str = ""
    entry_type: EntryType = "next_open"
    direction: str = "long"

    def min_bars(self, market: Market) -> int:
        raise NotImplementedError

    def _frame(self, b: pd.DataFrame, market: Market) -> pd.DataFrame:
        """Return a frame with a bool 'signal' column plus whatever _details needs."""
        raise NotImplementedError

    def _details(self, b: pd.DataFrame, f: pd.DataFrame, j: int, market: Market
                 ) -> tuple[float, float, float, dict[str, bool]]:
        """(entry_ref, structure_low, quality, checks) for row j."""
        raise NotImplementedError

    def signals(self, bars: pd.DataFrame, market: Market) -> pd.Series:
        out = pd.Series(False, index=bars.index)
        b = clean(bars)
        n = self.min_bars(market)
        if len(b) < n:
            return out
        sig = self._frame(b, market)["signal"].fillna(False).astype(bool)
        sig.iloc[: n - 1] = False
        out.loc[sig.index] = sig.values
        return out

    def candidate(self, bars: pd.DataFrame, i: int, symbol: str, market: Market) -> Candidate:
        return self.candidates(bars, [i], symbol, market)[0]

    def candidates(self, bars: pd.DataFrame, indices: list[int], symbol: str, market: Market
                   ) -> list[Candidate]:
        """Candidates for several bar positions, computing indicators once."""
        b = clean(bars)
        f = self._frame(b, market)
        atr_s = atr(b)
        dv_s = (b["close"] * b["volume"]).rolling(20, min_periods=1).mean()
        out = []
        for i in indices:
            j = int(b.index.searchsorted(bars.index[i], side="right")) - 1
            out.append(self._make(b, f, j, symbol, market, atr_s.iloc[j], dv_s.iloc[j]))
        return out

    def _make(self, b, f, j, symbol, market, a, dv) -> Candidate:
        entry_ref, structure_low, quality, checks = self._details(b, f, j, market)
        return Candidate(
            symbol=symbol, market=market, setup=self.name, signal_date=b.index[j].date(),
            entry_type=self.entry_type, entry_ref=float(entry_ref), structure_low=float(structure_low),
            atr=float(a) if not math.isnan(a) else 0.0, quality=round(unit(quality), 4),
            checks={k: bool(v) for k, v in checks.items()}, dollar_volume=float(dv), direction=self.direction,
        )
