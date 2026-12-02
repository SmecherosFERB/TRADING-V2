"""Daily crypto bars: Binance spot klines (main host, then public mirror), then Yahoo -USD."""
from __future__ import annotations

from datetime import date, datetime, timezone

import pandas as pd

from app.providers import http
from app.providers.base import first_ok
from app.providers.stocks import COLUMNS, _default_start, _finish, fetch_yahoo_chart

BINANCE_HOSTS = {"binance": "https://api.binance.com", "binance_mirror": "https://data-api.binance.vision"}


def fetch_binance(host: str, base: str, start: date, page_limit: int = 1000) -> pd.DataFrame:
    start_ms = int(datetime(start.year, start.month, start.day, tzinfo=timezone.utc).timestamp() * 1000)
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
    fetchers.append(("yahoo", lambda: fetch_yahoo_chart(f"{base}-USD", s)))
    return first_ok(fetchers)
