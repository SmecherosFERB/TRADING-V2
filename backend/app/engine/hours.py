"""When the exchange that sells the portfolio's funds is open: New York for the US funds, London for the European ones."""
from __future__ import annotations

from datetime import UTC, datetime, timedelta
from functools import lru_cache

import pandas_market_calendars as mcal

EXCHANGE = {"us": ("XNYS", "New York"), "european": ("XLON", "London")}


@lru_cache(maxsize=2)
def _calendar(name: str):
    return mcal.get_calendar(name)


def trading_hours(funds: str, now: datetime | None = None) -> dict:
    """The session that is open now, or else the next one; `early` when it ends sooner than usual (holiday eves)."""
    now = now or datetime.now(UTC)
    code, city = EXCHANGE[funds]
    s = _calendar(code).schedule(start_date=now.date() - timedelta(days=1), end_date=now.date() + timedelta(days=14))
    length = (s["market_close"] - s["market_open"])
    row = s[s["market_close"] > now].iloc[0]
    return {"city": city, "opens_at": row["market_open"].isoformat(), "closes_at": row["market_close"].isoformat(), "open": bool(row["market_open"] <= now),
            "early": bool(row["market_close"] - row["market_open"] < length.max())}
