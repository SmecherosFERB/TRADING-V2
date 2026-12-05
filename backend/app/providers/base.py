"""Fallback chains and a process-wide registry of data-source health."""
from __future__ import annotations

import logging
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime

import pandas as pd
import requests

from app.logs import RUN_CONTEXT

log = logging.getLogger("app.sources")


class SourceError(Exception):
    """Every source in a fallback chain failed."""


@dataclass
class SourceStatus:
    name: str
    ok: bool
    last_success: datetime | None = None
    last_error: str | None = None


STATUS: dict[str, SourceStatus] = {}
_lock = threading.Lock()


def _now() -> datetime:
    return datetime.now(UTC)


def record_success(name: str) -> None:
    with _lock:
        st = STATUS.setdefault(name, SourceStatus(name, True))
        st.ok, st.last_success = True, _now()


def record_failure(name: str, err: str) -> None:
    with _lock:
        st = STATUS.setdefault(name, SourceStatus(name, False))
        st.ok, st.last_error = False, err[:300]
        ctx = RUN_CONTEXT.get()
        seen = ctx.setdefault("failed_sources", set()) if ctx is not None else None
        first = seen is None or name not in seen
        if seen is not None:
            seen.add(name)
    if first:
        log.warning("source %s failed: %s", name, err[:300])


def source_status() -> list[SourceStatus]:
    with _lock:
        return sorted(STATUS.values(), key=lambda s: s.name)


# ---- breaker: a source that keeps rate-limiting or erroring is skipped for a while -------------------------------
BREAKER_FAILURES = 5     # consecutive rate-limit / server / network failures before a source is skipped
BREAKER_COOLDOWN = 120   # seconds; then the source is tried again


@dataclass
class Breaker:
    failures: int = 0
    open_until: float = 0.0


BREAKERS: dict[str, Breaker] = {}
_mono = time.monotonic


def _transient(e: Exception) -> bool:
    """Rate limits, refusals (403, 451 "blocked in this region"), server errors and network problems say something
    about the source; a 404 or empty answer is about one symbol and must not take the source out for everyone."""
    if isinstance(e, requests.HTTPError):
        code = getattr(e.response, "status_code", None)
        return code in (403, 429, 451) or (code is not None and code >= 500)
    if any(c.__name__ == "NetworkError" and c.__module__.startswith("ccxt") for c in type(e).__mro__):
        return True  # ccxt: rate limits, DDoS protection, exchange down, timeouts (not BadSymbol)
    return isinstance(e, (requests.ConnectionError, requests.Timeout))


def breaker_open(name: str) -> bool:
    with _lock:
        b = BREAKERS.get(name)
        return b is not None and b.open_until > _mono()


def seconds_until_a_source_reopens() -> float:
    """Seconds until the first open breaker closes (0 when none is open)."""
    now = _mono()
    with _lock:
        waits = [b.open_until - now for b in BREAKERS.values() if b.open_until > now]
    return min(waits) if waits else 0.0


def _breaker_result(name: str, ok: bool, transient: bool = False) -> None:
    opened = None
    with _lock:
        b = BREAKERS.setdefault(name, Breaker())
        if ok:
            b.failures, b.open_until = 0, 0.0
        elif transient:
            b.failures += 1
            if b.failures >= BREAKER_FAILURES and b.open_until <= _mono():  # don't stretch an open cooldown
                b.open_until = _mono() + BREAKER_COOLDOWN
                opened = b.failures
    if opened:  # log outside the lock (the log handler writes to the database)
        log.warning("source %s skipped for %ds after %d failures in a row", name, BREAKER_COOLDOWN, opened)


def _is_empty(result: object) -> bool:
    if isinstance(result, (pd.DataFrame, pd.Series)):
        return result.empty
    return result is None or (hasattr(result, "__len__") and len(result) == 0)  # type: ignore[arg-type]


def first_ok[T](fetchers: list[tuple[str, Callable[[], T]]]) -> tuple[T, str]:
    errors: list[str] = []
    for name, fn in fetchers:
        if breaker_open(name):
            errors.append(f"{name}: skipped (cooling down after repeated failures)")
            continue
        try:
            result = fn()
        except Exception as e:  # noqa: BLE001 - any source failure falls through
            msg = f"{type(e).__name__}: {e}"
            record_failure(name, msg)
            _breaker_result(name, False, _transient(e))
            errors.append(f"{name}: {msg}")
            continue
        if _is_empty(result):
            record_failure(name, "empty result")
            errors.append(f"{name}: empty result")
            continue
        record_success(name)
        _breaker_result(name, True)
        return result, name
    raise SourceError("; ".join(errors))
