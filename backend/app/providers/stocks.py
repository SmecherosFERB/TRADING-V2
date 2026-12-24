"""Daily stock bars: Yahoo chart API, falling back to Stooq."""
from __future__ import annotations

import io
import logging
from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

import pandas as pd

from app.providers import http
from app.providers.base import first_ok

log = logging.getLogger(__name__)
YAHOO_CHART = "https://query1.finance.yahoo.com/v8/finance/chart/{symbol}"
STOOQ_URL = "https://stooq.com/q/d/l/?s={symbol}&i=d"
COLUMNS = ["open", "high", "low", "close", "volume"]
HISTORY_YEARS = 10
HOLE_DAYS = 10                 # how far back an empty daily bar is rebuilt from intraday prices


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


def put_last_close(payload: dict) -> None:
    """After midnight UTC Yahoo blanks the close of the day that just ended, for hours. Its header still has it: used when it is
    from that same day. On the last day the adjusted price is the price itself."""
    res = payload["chart"]["result"][0]
    ts, meta, closes = res.get("timestamp") or [], res["meta"], res["indicators"]["quote"][0].get("close") or []
    price, at = meta.get("regularMarketPrice"), meta.get("regularMarketTime")
    if not ts or len(closes) != len(ts) or closes[-1] is not None or not price or not at:
        return
    opened, seen = (datetime.fromtimestamp(t + meta.get("gmtoffset", 0), UTC).date() for t in (ts[-1], at))
    if opened == seen and res["indicators"]["quote"][0]["open"][-1] is not None:
        closes[-1] = price
        if adj := res["indicators"].get("adjclose"):
            adj[0]["adjclose"][-1] = price


def recent_holes(payload: dict, today: date) -> list[date]:
    """Recent sessions Yahoo lists without a price: its daily bar of the day before is sometimes empty for hours."""
    res = payload["chart"]["result"][0]
    closes, offset = res["indicators"]["quote"][0].get("close") or [], res["meta"].get("gmtoffset", 0)
    days = [datetime.fromtimestamp(t + offset, UTC).date() for t in res.get("timestamp") or []]
    return [d for d, c in zip(days, closes, strict=False) if c is None and today - timedelta(days=HOLE_DAYS) < d < today]


def fill_holes(df: pd.DataFrame, intraday: dict, holes: list[date], last_factor: float) -> pd.DataFrame:
    """The missing days built from half-hour bars, on the adjusted scale; the real daily bar replaces them at a later update."""
    half = parse_bars(intraday)
    rows = {}
    for d in holes:
        b = half[half.index.date == d]
        if len(b) >= 5:
            rows[pd.Timestamp(d)] = [b["open"].iloc[0], b["high"].max(), b["low"].min(), b["close"].iloc[-1], b["volume"].sum()]
    if not rows:
        return df
    new = pd.DataFrame.from_dict(rows, orient="index", columns=COLUMNS)
    new[["open", "high", "low", "close"]] *= last_factor
    return _finish(pd.concat([df, new]))


def parse_bars(payload: dict) -> pd.DataFrame:
    """Intraday bars by local time, raw prices."""
    res = payload["chart"]["result"][0]
    q = res["indicators"]["quote"][0]
    at = pd.to_datetime([t + res["meta"].get("gmtoffset", 0) for t in res.get("timestamp") or []], unit="s")
    return pd.DataFrame({k: q.get(k) for k in COLUMNS}, at).astype(float).dropna(subset=["open", "close"])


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
    payload = r.json()
    put_last_close(payload)
    df = parse_yahoo_chart(payload)
    holes = recent_holes(payload, datetime.now(ZoneInfo("America/New_York")).date())
    if holes and len(df):
        try:
            half = http.get(YAHOO_CHART.format(symbol=yahoo_sym), params={"interval": "30m", "range": "1mo"}, retries=1).json()
            res = payload["chart"]["result"][0]
            adj = res["indicators"].get("adjclose")
            pairs = [(a, c) for a, c in zip(adj[0]["adjclose"], res["indicators"]["quote"][0]["close"], strict=False) if a and c] if adj else []
            df = fill_holes(df, half, holes, pairs[-1][0] / pairs[-1][1] if pairs else 1.0)
        except Exception as e:  # noqa: BLE001 - the daily bars are still good without the missing day
            log.warning("%s: the missing day %s could not be filled: %s", yahoo_sym, holes[-1], e)
    return df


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
