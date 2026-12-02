"""Application logs persisted to SQLite, tagged with the current run (market + run id)."""
from __future__ import annotations

import contextlib
import logging
import sqlite3
import threading
import traceback
from contextvars import ContextVar
from datetime import datetime, timezone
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
            row = (datetime.fromtimestamp(record.created, timezone.utc).isoformat(timespec="milliseconds"),
                   record.levelname, record.name, record.getMessage(), ctx.get("market"), ctx.get("run_id"), tb)
            with self._lock_db:
                conn = self._connection()
                conn.execute("INSERT INTO logs(ts, level, logger, message, market, run_id, traceback) "
                             "VALUES (?,?,?,?,?,?,?)", row)
                conn.commit()
        except Exception:  # noqa: BLE001 - logging must never break the app
            self.handleError(record)


def install_logging(db_path: Path, level: int = logging.INFO) -> DbLogHandler:
    root = logging.getLogger()
    for h in list(root.handlers):
        if isinstance(h, DbLogHandler):
            root.removeHandler(h)
    handler = DbLogHandler(db_path)
    handler.setLevel(level)
    root.addHandler(handler)
    if root.level == logging.NOTSET or root.level > level:
        root.setLevel(level)
    for name in ("uvicorn.error", "apscheduler"):
        lg = logging.getLogger(name)
        lg.setLevel(logging.WARNING if name == "apscheduler" else logging.INFO)
        lg.propagate = True
    return handler
