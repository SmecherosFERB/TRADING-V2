"""Live prices for the trial, from Yahoo's public chart service: seconds old for the funds, 15 minutes for the VIX."""
from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import UTC, date, datetime

import numpy as np
import pandas as pd

from app.engine import intraday
from app.providers import http
from app.providers.enrich import YAHOO_CHART
from app.providers.live import last_prices

log = logging.getLogger(__name__)
NEW_YORK = "America/New_York"
FRESH, FRESH_INDEX = 180, 25 * 60            # seconds a price may be old; the VIX is delayed by design
COINS = ("BTC", "ETH")


class NoPrice(Exception):
    """No price fresh enough to trade on."""


@dataclass(frozen=True)
class Quote:
    price: float
    at: datetime
    before: float | None                     # the last close, on today's scale (after splits)


def _chart(symbol: str, span: str, step: str, **more) -> dict:
    r = http.get(YAHOO_CHART.format(sym=symbol), params={"interval": step, "range": span, **more}, headers={"User-Agent": "Mozilla/5.0"},
                 timeout=8, retries=1)
    return r.json()["chart"]["result"][0]


def bars_of(chart: dict) -> pd.DataFrame:
    """Open, high, low, close and volume by New York time; minutes without a trade left out."""
    q = chart["indicators"]["quote"][0]
    at = pd.to_datetime(chart["timestamp"], unit="s", utc=True).tz_convert(NEW_YORK)
    d = pd.DataFrame({k: pd.array(q[k], dtype="float64") for k in ("open", "high", "low", "close", "volume")}, at).astype(float)
    return d[~d.index.duplicated()].dropna(subset=["open", "close"]).fillna({"volume": 0.0})


class LiveFeed:
    def quote(self, symbol: str, now: datetime, max_age: float = FRESH) -> Quote:
        if symbol in COINS:
            hit = last_prices([("crypto", symbol)]).get(("crypto", symbol))
            if hit is None:
                raise NoPrice(symbol)
            at, price, before = datetime.fromisoformat(hit["at"]), hit["price"], None
        else:
            m = _chart(symbol, "1d", "1d")["meta"]
            at, price = datetime.fromtimestamp(m["regularMarketTime"], UTC), float(m["regularMarketPrice"])
            before = m.get("previousClose") or m.get("chartPreviousClose")
        if (now - at).total_seconds() > max_age or not price > 0:
            raise NoPrice(f"{symbol}: the newest price is from {at:%H:%M} UTC")
        return Quote(price, at, float(before) if before else None)

    def today(self, symbol: str, day: date) -> pd.DataFrame:
        """Today's one-minute bars."""
        d = intraday.session(bars_of(_chart(symbol, "1d", "1m")))
        return d[d.index.date == day]

    def past(self, symbol: str, day: date, sessions: int = intraday.DAYS + 1) -> list[pd.DataFrame]:
        """The sessions before `day`, in half-hour bars: enough for prices at the half hours, the open and the close."""
        d = intraday.session(bars_of(_chart(symbol, "1mo", "30m")))
        d = d[np.isin(intraday.minute_of(d.index) % 30, (0,)) & (d.index.date < day)]
        days = [x for _, x in d.groupby(d.index.date)]
        if len(days) < sessions:
            raise NoPrice(f"{symbol}: only {len(days)} past sessions")
        return days[-sessions:]

    def dividend(self, symbol: str, day: date) -> float:
        """Paid per share to whoever held it into `day`."""
        paid = (_chart(symbol, "1mo", "1d", events="div").get("events") or {}).get("dividends") or {}
        return sum(float(p["amount"]) for p in paid.values() if datetime.fromtimestamp(p["date"], UTC).date() == day)

    def close(self, symbol: str, day: date) -> float:
        """The official close of a finished day; falls back to the last half hour when the daily bar has a hole."""
        for span, step in (("1mo", "1d"), ("1mo", "30m")):
            d = bars_of(_chart(symbol, span, step))
            hit = d[d.index.date == day]
            if len(hit):
                return float(hit["close"].iloc[-1])
        raise NoPrice(f"{symbol}: no close for {day}")
