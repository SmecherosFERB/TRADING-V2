"""The price right now of a handful of symbols: Yahoo's chart for both markets, Binance's ticker for coins it lacks."""
from __future__ import annotations

import logging
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime

from app.providers import http
from app.providers.base import first_ok
from app.providers.crypto import BINANCE_HOSTS
from app.providers.enrich import YAHOO_CHART

log = logging.getLogger(__name__)
TIMEOUT, KEEP = 5, 60          # seconds per request; seconds a price is reused
_cache: dict[tuple[str, str], tuple[float, dict]] = {}


def _yahoo(market: str, symbol: str) -> dict:
    name = {"crypto": f"{symbol}-USD", "europe": f"{symbol}.L"}.get(market, symbol.replace(".", "-"))
    r = http.get(YAHOO_CHART.format(sym=name), params={"interval": "1d", "range": "1d"}, headers={"User-Agent": "Mozilla/5.0"},
                 timeout=TIMEOUT, retries=0)
    meta = r.json()["chart"]["result"][0]["meta"]
    return {"price": float(meta["regularMarketPrice"]), "at": datetime.fromtimestamp(meta["regularMarketTime"], UTC).isoformat()}


def _binance(symbol: str) -> dict:
    r = http.get(f"{BINANCE_HOSTS['binance_mirror']}/api/v3/ticker/price", params={"symbol": f"{symbol}USDT"}, timeout=TIMEOUT, retries=0)
    return {"price": float(r.json()["price"]), "at": datetime.now(UTC).isoformat()}


def _one(key: tuple[str, str]) -> dict | None:
    market, symbol = key
    if (hit := _cache.get(key)) and time.time() - hit[0] < KEEP:
        return hit[1]
    sources = [("yahoo_live", lambda: _yahoo(market, symbol))]
    if market == "crypto":
        sources.insert(0, ("binance_live", lambda: _binance(symbol)))
    try:
        got, _ = first_ok(sources)
    except Exception as e:  # noqa: BLE001 - the last stored close is used instead
        log.warning("no live price for %s: %s", symbol, e)
        return None
    if not got["price"] > 0:
        return None
    _cache[key] = (time.time(), got)
    return got


def last_prices(symbols: list[tuple[str, str]]) -> dict[tuple[str, str], dict]:
    """(market, symbol) → {price, at}; symbols without a live price are left out."""
    if not symbols:
        return {}
    with ThreadPoolExecutor(8) as pool:
        return {k: v for k, v in zip(symbols, pool.map(_one, symbols), strict=True) if v is not None}
