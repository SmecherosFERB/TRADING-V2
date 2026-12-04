"""Daily stock bars: Yahoo chart API, falling back to Stooq."""
from __future__ import annotations

import io
from datetime import UTC, date, datetime, timedelta

import pandas as pd

from app.providers import http
from app.providers.base import first_ok

YAHOO_CHART = "https://query1.finance.yahoo.com/v8/finance/chart/{symbol}"
STOOQ_URL = "https://stooq.com/q/d/l/?s={symbol}&i=d"
COLUMNS = ["open", "high", "low", "close", "volume"]
HISTORY_YEARS = 10


def yahoo_symbol(symbol: str) -> str:
    return symbol.replace(".", "-")


def stooq_symbol(symbol: str) -> str:
    return symbol.lower().replace(".", "-") + ".us"


def _default_start(start: date | None) -> date:
    return start or (date.today() - timedelta(days=365 * HISTORY_YEARS + 5))


def _finish(df: pd.DataFrame) -> pd.DataFrame:
    df = df[COLUMNS].astype(float)
    df = df[df["close"].notna() & (df["close"] > 0)]
    df.index.name = "date"
    df = df[~df.index.duplicated(keep="last")].sort_index()
    return df


def parse_yahoo_chart(payload: dict) -> pd.DataFrame:
    res = payload["chart"]["result"][0]
    ts = res.get("timestamp") or []
    if not ts:
        return pd.DataFrame(columns=COLUMNS)
    offset = res["meta"].get("gmtoffset", 0)
    q = res["indicators"]["quote"][0]
    df = pd.DataFrame({k: q.get(k) for k in COLUMNS})
    dates = pd.to_datetime([t + offset for t in ts], unit="s").normalize()
    df.index = pd.DatetimeIndex(dates)
    adj = res["indicators"].get("adjclose")
    if adj:
        factor = pd.Series(adj[0]["adjclose"], index=df.index, dtype=float) / df["close"].astype(float)
        for col in ("open", "high", "low", "close"):
            df[col] = df[col].astype(float) * factor
    return _finish(df.dropna(subset=["close"]))


def fetch_yahoo_chart(yahoo_sym: str, start: date) -> pd.DataFrame:
    p1 = int(datetime(start.year, start.month, start.day, tzinfo=UTC).timestamp())
    p2 = int(datetime.now(UTC).timestamp()) + 86400
    r = http.get(
        YAHOO_CHART.format(symbol=yahoo_sym),
        params={
            "period1": p1,
            "period2": p2,
            "interval": "1d",
            "events": "div,splits",
            "includeAdjustedClose": "true",
        },
        retries=1,  # Stooq is the backup: hand over quickly when Yahoo rate-limits
    )
    return parse_yahoo_chart(r.json())


def fetch_stooq(symbol: str, start: date) -> pd.DataFrame:
    r = http.get(STOOQ_URL.format(symbol=stooq_symbol(symbol)))
    raw = pd.read_csv(io.StringIO(r.text))
    if "Date" not in raw.columns:
        raise ValueError("unexpected stooq payload")
    raw.columns = [c.lower() for c in raw.columns]
    raw.index = pd.DatetimeIndex(pd.to_datetime(raw.pop("date")))
    df = _finish(raw)
    return df[df.index >= pd.Timestamp(start)]


def fetch_stock_daily(symbol: str, start: date | None = None) -> tuple[pd.DataFrame, str]:
    s = _default_start(start)
    return first_ok(
        [
            ("yahoo", lambda: fetch_yahoo_chart(yahoo_symbol(symbol), s)),
            ("stooq", lambda: fetch_stooq(symbol, s)),
        ]
    )
