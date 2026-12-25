"""Parquet cache of daily bars with incremental updates and an incomplete-bar guard."""
from __future__ import annotations

import logging
import threading
from collections import OrderedDict
from collections.abc import Callable
from datetime import date, datetime, timedelta
from functools import lru_cache
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd
import pandas_market_calendars as mcal
import pyarrow as pa

from app.models import Market

log = logging.getLogger(__name__)

NY = ZoneInfo("America/New_York")
UTC = ZoneInfo("UTC")
CLOSE_GRACE = timedelta(minutes=15)
OVERLAP_DAYS = 5
# overlap closes off by more than this on the oldest shared days (one corrected close is not enough) => vendor
# re-adjusted history. Stocks: small enough to see a T-bill fund's
# monthly 0.3% payout (at 0.5% every dividend below it left a false drop in the history, and BIL never earned anything);
# coins have no dividends, and two exchanges' closes differ by more than that.
ADJUST_TOLERANCE = {"stocks": 0.001, "europe": 0.001, "crypto": 0.005}
ANY_JUMP = 0.005         # a single shared close this far off is enough to download everything again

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


def is_split(factor: float) -> bool:
    """A re-adjustment this large changes the number of shares; a smaller one is a dividend."""
    return not 0.8 < factor < 1.25


def _adjustment_factor(cached: pd.DataFrame | None, fresh: pd.DataFrame, market: str = "stocks") -> float | None:
    """New/old price scale of the history before the overlap, if it was re-adjusted (a payout inside the overlap only
    moves the days before it, so the oldest shared days count)."""
    if cached is None or cached.empty or fresh.empty:
        return None
    common = cached.index.intersection(fresh.index)
    if len(common) == 0:
        return None
    ratio = fresh.loc[common, "close"] / cached.loc[common, "close"]
    old = float(ratio.iloc[:3].median())
    if abs(old - 1) > ADJUST_TOLERANCE[market] or ((ratio - 1).abs() > ANY_JUMP).any():
        return old
    return None


def _with_older(cached: pd.DataFrame, fresh: pd.DataFrame, factor: float) -> pd.DataFrame:
    """A full download from a backup source can be much shorter (Kraken gives two years): the days before it are kept, on the new scale."""
    if fresh.empty:
        return cached
    older = cached[cached.index < fresh.index[0]].copy()
    if older.empty:
        return fresh
    older[["open", "high", "low", "close"]] *= factor
    if is_split(factor):
        older["volume"] /= factor
    return pd.concat([older, fresh])


def _safe(symbol: str) -> str:
    return symbol.replace(".", "_").replace("/", "_")


KEPT = 40   # price files kept in memory, about 10 MB


class BarStore:
    def __init__(self, root: Path):
        self.root = Path(root)
        self._locks: dict[str, threading.Lock] = {}
        self._guard = threading.Lock()
        # (market, symbol) -> new/old price factor detected on the last update (split, etc.)
        self.adjustments: dict[tuple[str, str], float] = {}
        # (market, symbol) -> where the last update got its bars ("yahoo", "stooq", …, or "up to date")
        self.last_source: dict[tuple[str, str], str] = {}
        # histories to download again in full at the next update (the old bars stay until the new ones are here)
        self.stale_history: set[tuple[str, str]] = set()
        # the last files read: a page asks for the same few funds many times
        self._read: OrderedDict[Path, tuple[tuple[int, int, int], pd.DataFrame]] = OrderedDict()

    def path(self, market: Market, symbol: str) -> Path:
        return self.root / market / f"{_safe(symbol)}.parquet"

    def _lock(self, key: str) -> threading.Lock:
        with self._guard:
            return self._locks.setdefault(key, threading.Lock())

    def load(self, market: Market, symbol: str) -> pd.DataFrame | None:
        p = self.path(market, symbol)
        try:
            st = p.stat()
        except FileNotFoundError:
            return None
        version = (st.st_ino, st.st_mtime_ns, st.st_size)
        with self._guard:
            hit = self._read.get(p)
            if hit and hit[0] == version:
                self._read.move_to_end(p)
                return hit[1].copy()
        try:
            df = pd.read_parquet(p)
        except PermissionError:
            raise
        except (pa.ArrowException, OSError) as e:       # cut short by a power failure: as if missing, the next run downloads it again
            log.warning("damaged price file %s (%s): it will be downloaded again", p.name, e)
            return None
        df.index.name = "date"
        with self._guard:
            self._read[p] = (version, df)
            while len(self._read) > KEPT:
                self._read.popitem(last=False)
        return df.copy()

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
            again = (market, symbol) in self.stale_history
            if not again and session is not None and cached is not None and not cached.empty and cached.index[-1].date() >= session:
                self.last_source[(market, symbol)] = "up to date"
                return cached
            start = None
            if cached is not None and not cached.empty:
                start = (cached.index[-1] - pd.Timedelta(days=OVERLAP_DAYS)).date()
            fresh, source = fetch(start)
            factor = _adjustment_factor(cached, fresh, market)
            if factor is not None or again:
                fresh, source = fetch(None)
                if market == "crypto" and factor is not None and not again:
                    fresh = _with_older(cached, fresh, factor)
                cached = None
                self.stale_history.discard((market, symbol))
            if factor is not None:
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
