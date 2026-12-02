"""Application logs persisted to SQLite, tagged with the current run (market + run id)."""
from __future__ import annotations

import contextlib
import logging
import sqlite3
import threading
import traceback
from contextvars import ContextVar
from datetime import UTC, datetime
from pathlib import Path

RUN_CONTEXT: ContextVar[dict | None] = ContextVar("run_context", default=None)


@contextlib.contextmanager
def run_context(market: str, run_id: int):
    token = RUN_CONTEXT.set({"market": market, "run_id": run_id})
    try:
        yield
    finally:
        RUN_CONTEXT.reset(token)


class DbLogHandler(logging.Handler):
    def __init__(self, db_path: Path):
        super().__init__()
        self.db_path = Path(db_path)
        self._lock_db = threading.Lock()
        self._conn: sqlite3.Connection | None = None

    def _connection(self) -> sqlite3.Connection:
        if self._conn is None:
            from app import db

            self._conn = db.connect(self.db_path)
        return self._conn

    def emit(self, record: logging.LogRecord) -> None:
        try:
            ctx = RUN_CONTEXT.get() or {}
            tb = "".join(traceback.format_exception(*record.exc_info)) if record.exc_info else None
            row = (datetime.fromtimestamp(record.created, UTC).isoformat(timespec="milliseconds"),
                   record.levelname, record.name, record.getMessage(), ctx.get("market"), ctx.get("run_id"), tb)
            with self._lock_db:
                conn = self._connection()
                conn.execute("INSERT INTO logs(ts, level, logger, message, market, run_id, traceback) "
                             "VALUES (?,?,?,?,?,?,?)", row)
                conn.commit()
        except Exception:  # noqa: BLE001 - logging must never break the app
            self.handleError(record)


class _NotUvicorn(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        return not record.name.startswith("uvicorn")


def install_logging(db_path: Path, level: int = logging.INFO) -> DbLogHandler:
    """Root handler for app/apscheduler records, plus a direct handler on uvicorn.error
    (uvicorn's own logger tree does not propagate to the root)."""
    root = logging.getLogger()
    uv = logging.getLogger("uvicorn.error")
    for lg in (root, uv):
        for h in list(lg.handlers):
            if isinstance(h, DbLogHandler):
                lg.removeHandler(h)
    handler = DbLogHandler(db_path)
    handler.setLevel(level)
    handler.addFilter(_NotUvicorn())
    root.addHandler(handler)
    if root.level == logging.NOTSET or root.level > level:
        root.setLevel(level)
    uv_handler = DbLogHandler(db_path)
    uv_handler.setLevel(logging.WARNING)
    uv.addHandler(uv_handler)
    logging.getLogger("apscheduler").setLevel(logging.WARNING)
    return handler
