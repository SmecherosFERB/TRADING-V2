"""Daily crypto bars: Binance spot klines (main host, then public mirror), then OKX / Kraken / Coinbase through ccxt,
then Yahoo -USD."""
from __future__ import annotations

import threading
from datetime import UTC, date, datetime

import pandas as pd

from app.providers import http
from app.providers.base import first_ok
from app.providers.stocks import COLUMNS, _default_start, _finish, fetch_yahoo_chart

BINANCE_HOSTS = {"binance": "https://api.binance.com", "binance_mirror": "https://data-api.binance.vision"}
CCXT_EXCHANGES = {"okx": "USDT", "kraken": "USD", "coinbase": "USD"}  # exchange id → quote currency, tried in order
DAY_MS = 86_400_000
_local = threading.local()  # ccxt instances are not thread-safe: one per worker thread


def _exchange(name: str):
    """A cached ccxt exchange (public endpoints only, no keys); markets load once per thread."""
    import ccxt  # imported lazily: large module, only needed when Binance fails

    cache = getattr(_local, "ex", None)
    if cache is None:
        cache = _local.ex = {}
    if name not in cache:
        ex = getattr(ccxt, name)({"enableRateLimit": True, "timeout": 20_000})
        # ccxt ignores the standard proxy / CA-bundle environment settings by default; honour them like the rest of
        # the app (corporate or proxied networks), otherwise every request fails certificate checks there
        ex.session.trust_env = True
        cache[name] = ex
    return cache[name]


def fetch_ccxt(name: str, base: str, start: date, limit: int = 300) -> pd.DataFrame:
    """Daily candles from any ccxt exchange, paging forward from `start`."""
    ex = _exchange(name)
    symbol = f"{base}/{CCXT_EXCHANGES[name]}"
    since = int(datetime(start.year, start.month, start.day, tzinfo=UTC).timestamp() * 1000)
    now_ms = int(datetime.now(UTC).timestamp() * 1000)
    rows: list[list] = []
    while True:
        page = ex.fetch_ohlcv(symbol, "1d", since=since, limit=limit)
        if not page:
            break
        rows.extend(page)
        last = int(page[-1][0])
        if len(page) < limit or last + DAY_MS > now_ms:
            break
        since = last + DAY_MS
    if not rows:
        return pd.DataFrame(columns=COLUMNS)
    df = pd.DataFrame({k: [float(r[i]) for r in rows] for i, k in enumerate(COLUMNS, start=1)},
                      index=pd.DatetimeIndex(pd.to_datetime([int(r[0]) for r in rows], unit="ms").normalize()))
    return _finish(df)


def fetch_binance(host: str, base: str, start: date, page_limit: int = 1000) -> pd.DataFrame:
    start_ms = int(datetime(start.year, start.month, start.day, tzinfo=UTC).timestamp() * 1000)
    rows: list[list] = []
    while True:
        r = http.get(
            f"{host}/api/v3/klines",
            params={"symbol": f"{base}USDT", "interval": "1d", "startTime": start_ms, "limit": page_limit},
        )
        page = r.json()
        if not isinstance(page, list):
            raise ValueError(f"unexpected binance payload: {str(page)[:120]}")
        rows.extend(page)
        if len(page) < page_limit:
            break
        start_ms = int(page[-1][0]) + 86_400_000
    if not rows:
        return pd.DataFrame(columns=COLUMNS)
    df = pd.DataFrame(
        {
            "open": [float(x[1]) for x in rows],
            "high": [float(x[2]) for x in rows],
            "low": [float(x[3]) for x in rows],
            "close": [float(x[4]) for x in rows],
            "volume": [float(x[5]) for x in rows],
        },
        index=pd.DatetimeIndex(pd.to_datetime([int(x[0]) for x in rows], unit="ms").normalize()),
    )
    return _finish(df)


def fetch_crypto_daily(
    base: str, start: date | None = None, page_limit: int = 1000
) -> tuple[pd.DataFrame, str]:
    s = _default_start(start)
    base = base.upper()
    fetchers = [
        (name, (lambda h=host: fetch_binance(h, base, s, page_limit)))
        for name, host in BINANCE_HOSTS.items()
    ]
    fetchers += [(f"ccxt_{name}", (lambda n=name: fetch_ccxt(n, base, s))) for name in CCXT_EXCHANGES]
    fetchers.append(("yahoo", lambda: fetch_yahoo_chart(f"{base}-USD", s)))
    return first_ok(fetchers)
