"""Prices and names for a symbol the app does not follow: Yahoo's search and daily chart. Only the typed text or symbol is sent."""
from __future__ import annotations

import re
import time
from datetime import date, datetime, timedelta

import pandas as pd
import requests

from app.models import Market
from app.providers import http
from app.providers.crypto import BINANCE_HOSTS, fetch_binance
from app.providers.stocks import (
    YAHOO_CHART,
    _default_start,
    fetch_yahoo_chart,
    parse_yahoo_chart,
    put_last_close,
    yahoo_symbol,
)
from app.store import drop_incomplete

SEARCH = "https://query2.finance.yahoo.com/v1/finance/search"
UA = {"User-Agent": "Mozilla/5.0"}
KIND = {"EQUITY": "Stock", "ETF": "Fund", "CRYPTOCURRENCY": "Coin"}
KEEP = 3600                    # seconds
_searches: dict[str, tuple[float, list[dict]]] = {}
_bars: dict[tuple[str, str], tuple[float, tuple[pd.DataFrame, str]]] = {}


def is_foreign(symbol: str) -> bool:
    """TLV.RO, VWCE.DE, VUAA.L: listed outside the US. BRK.B is a US share class."""
    m = re.search(r"\.([A-Z]+)$", symbol)
    return bool(m) and (len(m[1]) > 1 or m[1] in "LF")


def _kept[K, V](cache: dict[K, tuple[float, V]], key: K, get) -> V:
    if (hit := cache.get(key)) and time.monotonic() - hit[0] < KEEP:
        return hit[1]
    got = get()
    if len(cache) >= 60:
        cache.pop(next(iter(cache)))
    cache[key] = (time.monotonic(), got)
    return got


def search(text: str) -> list[dict]:
    """[{symbol, market, name, kind}] for a name or a part of a symbol; no futures, options or indices."""
    def ask() -> list[dict]:
        r = http.get(SEARCH, params={"q": text, "quotesCount": 12, "newsCount": 0}, headers=UA, timeout=5, retries=0)
        out = []
        for q in r.json().get("quotes") or []:
            kind, symbol = KIND.get(q.get("quoteType")), str(q.get("symbol") or "").upper()
            coin = kind == "Coin"
            if not kind or (coin and not symbol.endswith("-USD")):
                continue
            symbol = symbol.removesuffix("-USD") if coin else re.sub(r"-([A-Z])$", r".\1", symbol)
            out.append({"symbol": symbol, "market": "crypto" if coin else "stocks", "kind": kind,
                        "name": (q.get("longname") or q.get("shortname") or symbol).removesuffix(" USD") if coin else q.get("longname") or q.get("shortname") or symbol,
                        "where": None if coin else q.get("exchDisp")})
        return out
    return _kept(_searches, text.lower(), ask)


def _foreign(symbol: str) -> tuple[pd.DataFrame, str]:
    start = _default_start(None)
    day = 86400
    r = http.get(YAHOO_CHART.format(symbol=symbol), params={"period1": int(datetime(start.year, start.month, start.day).timestamp()),
                 "period2": int(time.time()) + day, "interval": "1d", "includeAdjustedClose": "true"}, headers=UA, retries=1)
    payload = r.json()
    put_last_close(payload)
    return parse_yahoo_chart(payload), payload["chart"]["result"][0]["meta"].get("currency") or "?"


def _coin(symbol: str) -> pd.DataFrame:
    try:
        df = fetch_binance(BINANCE_HOSTS["binance_mirror"], symbol, _default_start(None))
    except requests.RequestException:
        df = None
    return fetch_yahoo_chart(f"{symbol}-USD", _default_start(None)) if df is None or df.empty else df


def bars(market: Market, symbol: str, now: datetime) -> tuple[pd.DataFrame, str]:
    """(finished daily bars of up to ten years, currency), kept in memory for an hour: never written to the app's own price files.
    The sources are asked directly: a mistyped symbol must not show up in Health as a source that fails."""
    def ask() -> tuple[pd.DataFrame, str]:
        if market == "crypto":
            return drop_incomplete(_coin(symbol), "crypto", now), "USD"
        if is_foreign(symbol):
            df, currency = _foreign(symbol)
            today: date = now.date() - timedelta(days=1)
            return df[df.index <= pd.Timestamp(today)], currency
        return drop_incomplete(fetch_yahoo_chart(yahoo_symbol(symbol), _default_start(None)), "stocks", now), "USD"
    return _kept(_bars, (market, symbol), ask)
