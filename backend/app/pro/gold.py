"""Gold for Crypto Pro: XAU/USD spot prices and 15-minute candles, served by the app (the exchanges Crypto Pro uses
have no spot gold).

- Live price: Swissquote's free public quote feed (real XAU/USD spot bid/ask, no account or key). Polled when a gold
  bot asks for data, at most every POLL_SECONDS, so it costs nothing while no gold bot runs.
- Candles: every new quote updates the current 15-minute candle (mid price) in the Crypto Pro database.
- Warm-up and gaps: MA 60 needs 60 candles (15 hours). Missing candles are filled from COMEX gold futures (Yahoo GC=F,
  15m, ~60 days), shifted by the current spot−futures gap. A constant shift doesn't change where moving averages
  cross. Spot candles are never replaced.
"""
from __future__ import annotations

import sqlite3
import threading
import time
from pathlib import Path

from fastapi import APIRouter, HTTPException, Query

from app.providers import http

SWISSQUOTE = "https://forex-data-feed.swissquote.com/public-quotes/bboquotes/instrument/XAU/USD"
YAHOO_GC = "https://query1.finance.yahoo.com/v8/finance/chart/GC=F?interval=15m&range=60d"
SOURCE = "Swissquote XAU/USD spot"
BAR_MS = 15 * 60 * 1000
HOUR_MS = 60 * 60 * 1000
POLL_SECONDS = 5
BACKFILL_SECONDS = 30 * 60
BACKFILL_RETRY_SECONDS = 60  # after a failed backfill
STALE_QUOTE_MS = 5 * 60 * 1000  # no new quote for this long: market closed (weekend, daily break) or feed stuck

SCHEMA = """
CREATE TABLE IF NOT EXISTS gold_bars (t INTEGER PRIMARY KEY, o REAL NOT NULL, h REAL NOT NULL, l REAL NOT NULL,
  c REAL NOT NULL, ticks INTEGER NOT NULL, source TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS gold_quote (id INTEGER PRIMARY KEY CHECK (id = 1), bid REAL NOT NULL, ask REAL NOT NULL,
  ts INTEGER NOT NULL);
"""


def parse_swissquote(data) -> tuple[float, float, int]:
    """(bid, ask, timestamp ms) from the first platform's "prime" spread profile (or its first profile)."""
    first = data[0]
    profiles = first["spreadProfilePrices"]
    p = next((x for x in profiles if x.get("spreadProfile") == "prime"), profiles[0])
    return float(p["bid"]), float(p["ask"]), int(first["ts"])


def parse_yahoo(data) -> list[tuple[int, float, float, float, float]]:
    res = data["chart"]["result"][0]
    q = res["indicators"]["quote"][0]
    out = []
    for t, o, h, lo, c in zip(res["timestamp"], q["open"], q["high"], q["low"], q["close"], strict=False):
        if None not in (o, h, lo, c):
            out.append((int(t) * 1000, float(o), float(h), float(lo), float(c)))
    return out


def fetch_swissquote() -> tuple[float, float, int]:
    return parse_swissquote(http.get(SWISSQUOTE, timeout=8, retries=0).json())


def fetch_gc_futures() -> list[tuple[int, float, float, float, float]]:
    return parse_yahoo(http.get(YAHOO_GC, timeout=20, retries=1).json())


class GoldFeed:
    def __init__(self, db_path: Path, fetch_quote=None, fetch_futures=None, clock=None):
        self.path = Path(db_path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        # looked up at call time, so tests can replace the module functions
        self._fetch_quote = fetch_quote or (lambda: fetch_swissquote())
        self._fetch_futures = fetch_futures or (lambda: fetch_gc_futures())
        self._clock = clock or (lambda: time.time())
        self._lock = threading.Lock()
        self._backfill_lock = threading.Lock()
        self._last_poll = 0.0
        self._next_backfill = 0.0
        with self._conn() as c:
            c.executescript(SCHEMA)

    def _conn(self) -> sqlite3.Connection:
        c = sqlite3.connect(self.path, timeout=10)
        c.execute("PRAGMA journal_mode=WAL")
        return c

    def _now_ms(self) -> int:
        return int(self._clock() * 1000)

    # ---- live quotes → candles ----------------------------------------------------------------------------
    def poll_once(self) -> None:
        bid, ask, ts = self._fetch_quote()
        mid = round((bid + ask) / 2, 4)
        t = ts // BAR_MS * BAR_MS
        with self._lock, self._conn() as c:
            last = c.execute("SELECT ts FROM gold_quote WHERE id = 1").fetchone()
            c.execute("INSERT OR REPLACE INTO gold_quote(id, bid, ask, ts) VALUES (1, ?, ?, ?)", (bid, ask, ts))
            if last and last[0] == ts:
                return  # the same quote again: not a new tick
            row = c.execute("SELECT h, l, ticks, source FROM gold_bars WHERE t = ?", (t,)).fetchone()
            if row is None or row[3] != "spot":  # a new candle, or the first spot tick replaces a futures fill
                c.execute("INSERT OR REPLACE INTO gold_bars(t, o, h, l, c, ticks, source) VALUES (?,?,?,?,?,1,'spot')",
                          (t, mid, mid, mid, mid))
            else:
                c.execute("UPDATE gold_bars SET h = ?, l = ?, c = ?, ticks = ticks + 1 WHERE t = ?",
                          (max(row[0], mid), min(row[1], mid), mid, t))

    def maybe_poll(self) -> None:
        if self._clock() - self._last_poll < POLL_SECONDS:
            return
        self._last_poll = self._clock()
        try:
            self.poll_once()
        except Exception:  # noqa: BLE001 — feed down: keep the last quote, the price endpoint reports it stale
            pass

    def price(self) -> dict:
        with self._conn() as c:
            r = c.execute("SELECT bid, ask, ts FROM gold_quote WHERE id = 1").fetchone()
        if r is None:
            return {"price": None, "open": False, "source": SOURCE}
        is_open = self._now_ms() - r[2] <= STALE_QUOTE_MS
        mid = round((r[0] + r[1]) / 2, 4)
        return {"price": mid if is_open else None, "last": mid, "bid": r[0], "ask": r[1], "ts": r[2], "open": is_open,
                "source": SOURCE}

    # ---- futures fill the warm-up and gaps ---------------------------------------------------------------
    def backfill(self) -> bool:
        """Fill missing candles from futures. True when it worked."""
        if self.price().get("last") is None:
            self.poll_once()  # the basis needs a spot quote
        bars = self._fetch_futures()
        q = self.price()
        if not bars or q.get("last") is None:
            return False
        basis = q["last"] - bars[-1][4]
        forming = self._now_ms() // BAR_MS * BAR_MS
        # only complete candles on a 15-minute boundary (Yahoo's live bar carries the current time instead)
        rows = [(t, o + basis, h + basis, lo + basis, c + basis) for t, o, h, lo, c in bars if t < forming and t % BAR_MS == 0]
        with self._lock, self._conn() as c:
            c.executemany("INSERT OR IGNORE INTO gold_bars(t, o, h, l, c, ticks, source) VALUES (?,?,?,?,?,0,'futures')",
                          [(t, round(o, 4), round(h, 4), round(lo, 4), round(cl, 4)) for t, o, h, lo, cl in rows])
        return True

    def maybe_backfill(self) -> None:
        """Every 30 minutes (a minute after a failure). Concurrent requests wait for it, so the first chart already
        has the warm-up candles."""
        with self._backfill_lock:
            if self._clock() < self._next_backfill:
                return
            try:
                ok = self.backfill()
            except Exception:  # noqa: BLE001 — Yahoo down: spot candles still work, the warm-up just takes longer
                ok = False
            self._next_backfill = self._clock() + (BACKFILL_SECONDS if ok else BACKFILL_RETRY_SECONDS)

    # ---- reading ------------------------------------------------------------------------------------------
    def candles(self, interval: str = "15m", limit: int = 200, start: int | None = None) -> list[list]:
        """Rows like Binance klines: [open time ms, open, high, low, close, ticks]. 15m stored; 1h built from them."""
        if interval not in ("15m", "1h"):
            raise ValueError(interval)
        with self._conn() as c:
            rows = c.execute("SELECT t, o, h, l, c, ticks FROM gold_bars ORDER BY t").fetchall()
        if interval == "1h":
            hours: dict[int, list] = {}
            for t, o, h, lo, cl, n in rows:
                k = t // HOUR_MS * HOUR_MS
                if k not in hours:
                    hours[k] = [k, o, h, lo, cl, n]
                else:
                    b = hours[k]
                    b[2], b[3], b[4], b[5] = max(b[2], h), min(b[3], lo), cl, b[5] + n
            rows = list(hours.values())
        out = [list(r) for r in rows if start is None or r[0] >= start]
        return out[:limit] if start is not None else out[-limit:]

    def sources(self) -> dict:
        with self._conn() as c:
            return dict(c.execute("SELECT source, COUNT(*) FROM gold_bars GROUP BY source").fetchall())


def make_gold_router(feed: GoldFeed) -> APIRouter:
    r = APIRouter(prefix="/gold", tags=["crypto-pro"])

    @r.get("/price")
    def price():
        feed.maybe_poll()
        return feed.price()

    @r.get("/candles")
    def candles(interval: str = "15m", limit: int = Query(200, ge=1, le=5000), start: int | None = None):
        if interval not in ("15m", "1h"):
            raise HTTPException(400, "Gold: 15m (and 1h) candles only")
        feed.maybe_poll()
        feed.maybe_backfill()
        return feed.candles(interval, limit, start)

    return r
