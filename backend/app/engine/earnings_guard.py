"""Earnings guard: a stock BUY right before the company reports risks a gap straight through the stop.

Checked every time the actions are read (not only on the signal's day), with the strategy's own windows:
  - report within `earnings.skip_days` trading days (today included) → SKIP;
  - report within `earnings.half_days` → half size (the trade would likely still be open on the report).
Only stocks; an unknown date changes nothing (the signal page says the date was unavailable).
"""
from __future__ import annotations

from datetime import date
from functools import lru_cache

from app.config import get_param
from app.engine.context import trading_days_until


@lru_cache(maxsize=4096)
def _days(today: date, report: date) -> int:
    return trading_days_until(today, report, "stocks")


def _day(d: date) -> str:
    return f"{d.strftime('%a %b')} {d.day}"


def earnings_check(signal: dict, today: date) -> tuple[str, str] | None:
    """('skip' | 'half', reason) or None. Call inside the signal's strategy scope."""
    if signal.get("market") != "stocks":
        return None
    raw = (signal.get("context") or {}).get("earnings_date")
    if not raw:
        return None
    report = date.fromisoformat(str(raw)[:10])
    n = _days(today, report)
    if n < 0:
        return None
    cfg = get_param("earnings") or {}
    skip, half = int(cfg.get("skip_days", 0) or 0), int(cfg.get("half_days", 0) or 0)
    when = "today" if n == 0 else "tomorrow" if n == 1 else f"in {n} trading days"
    if skip and n <= skip:
        return "skip", f"Earnings on {_day(report)} ({when}): a report gap can jump over the stop"
    if half and n <= half:
        return "half", f"Half size: earnings on {_day(report)} ({when}), likely while you still hold it"
    return None
