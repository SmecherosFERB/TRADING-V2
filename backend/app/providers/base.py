"""Fallback chains and a process-wide registry of data-source health."""
from __future__ import annotations

import threading
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime

import logging

import pandas as pd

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


def _is_empty(result: object) -> bool:
    if isinstance(result, (pd.DataFrame, pd.Series)):
        return result.empty
    return result is None or (hasattr(result, "__len__") and len(result) == 0)  # type: ignore[arg-type]


def first_ok[T](fetchers: list[tuple[str, Callable[[], T]]]) -> tuple[T, str]:
    errors: list[str] = []
    for name, fn in fetchers:
        try:
            result = fn()
        except Exception as e:  # noqa: BLE001 - any source failure falls through
            msg = f"{type(e).__name__}: {e}"
            record_failure(name, msg)
            errors.append(f"{name}: {msg}")
            continue
        if _is_empty(result):
            record_failure(name, "empty result")
            errors.append(f"{name}: empty result")
            continue
        record_success(name)
        return result, name
    raise SourceError("; ".join(errors))
