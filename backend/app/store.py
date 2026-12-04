"""Parquet cache of daily bars with incremental updates and an incomplete-bar guard."""
from __future__ import annotations

import threading
from collections.abc import Callable
from datetime import date, datetime, timedelta
from functools import lru_cache
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd
import pandas_market_calendars as mcal

from app.models import Market

NY = ZoneInfo("America/New_York")
UTC = ZoneInfo("UTC")
CLOSE_GRACE = timedelta(minutes=15)
OVERLAP_DAYS = 5
ADJUST_TOLERANCE = 0.005  # overlap closes differing by more than this => vendor re-adjusted history

Fetch = Callable[[date | None], tuple[pd.DataFrame, str]]


@lru_cache(maxsize=1)
def _nyse():
    return mcal.get_calendar("XNYS")


def last_completed_session(market: Market, now: datetime) -> date:
    if market == "crypto":
        return (now.astimezone(UTC) - timedelta(days=1)).date()
    ny_now = now.astimezone(NY)
    sched = _nyse().schedule(
        start_date=(ny_now - timedelta(days=14)).date(), end_date=ny_now.date()
    )
    closes = sched["market_close"]
    done = closes[closes + CLOSE_GRACE <= pd.Timestamp(now)]
    return done.index[-1].date()


def drop_incomplete(df: pd.DataFrame, market: Market, now: datetime) -> pd.DataFrame:
    if df.empty:
        return df
    cutoff = pd.Timestamp(last_completed_session(market, now))
    return df[df.index <= cutoff]


def _adjustment_factor(cached: pd.DataFrame | None, fresh: pd.DataFrame) -> float | None:
    """Median fresh/cached close ratio on overlapping days, if history was re-adjusted."""
    if cached is None or cached.empty or fresh.empty:
        return None
    common = cached.index.intersection(fresh.index)
    if len(common) == 0:
        return None
    ratio = fresh.loc[common, "close"] / cached.loc[common, "close"]
    if ((ratio - 1).abs() > ADJUST_TOLERANCE).any():
        return float(ratio.median())
    return None


def _safe(symbol: str) -> str:
    return symbol.replace(".", "_").replace("/", "_")


class BarStore:
    def __init__(self, root: Path):
        self.root = Path(root)
        self._locks: dict[str, threading.Lock] = {}
        self._guard = threading.Lock()
        # (market, symbol) -> new/old price factor detected on the last update (split, etc.)
        self.adjustments: dict[tuple[str, str], float] = {}
        # (market, symbol) -> where the last update got its bars ("yahoo", "stooq", …, or "up to date")
        self.last_source: dict[tuple[str, str], str] = {}

    def path(self, market: Market, symbol: str) -> Path:
        return self.root / market / f"{_safe(symbol)}.parquet"

    def _lock(self, key: str) -> threading.Lock:
        with self._guard:
            return self._locks.setdefault(key, threading.Lock())

    def load(self, market: Market, symbol: str) -> pd.DataFrame | None:
        p = self.path(market, symbol)
        if not p.exists():
            return None
        df = pd.read_parquet(p)
        df.index.name = "date"
        return df

    def save(self, market: Market, symbol: str, df: pd.DataFrame) -> None:
        p = self.path(market, symbol)
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_suffix(".tmp")
        df.to_parquet(tmp)
        tmp.replace(p)

    def update(self, market: Market, symbol: str, fetch: Fetch, now: datetime, session: date | None = None
               ) -> pd.DataFrame:
        """Download what is missing and merge it. With `session`, a cache that already holds that session's bar is
        returned as is (no request): re-runs and catch-ups cost nothing."""
        with self._lock(f"{market}:{symbol}"):
            cached = self.load(market, symbol)
            if session is not None and cached is not None and not cached.empty and cached.index[-1].date() >= session:
                self.last_source[(market, symbol)] = "up to date"
                return cached
            start = None
            if cached is not None and not cached.empty:
                start = (cached.index[-1] - pd.Timedelta(days=OVERLAP_DAYS)).date()
            fresh, source = fetch(start)
            factor = _adjustment_factor(cached, fresh)
            if factor is not None:
                fresh, source = fetch(None)
                cached = None
                self.adjustments[(market, symbol)] = factor
            if cached is not None and not cached.empty:
                merged = pd.concat([cached, fresh])
                merged = merged[~merged.index.duplicated(keep="last")].sort_index()
            else:
                merged = fresh.sort_index()
            merged = drop_incomplete(merged, market, now)
            self.save(market, symbol, merged)
            self.last_source[(market, symbol)] = source
            return merged
