import logging
import threading
from datetime import UTC, datetime, timedelta

import pytest

from app import db
from app.logs import DbLogHandler, install_logging, run_context


@pytest.fixture
def handler(tmp_path):
    h = install_logging(tmp_path / "t.db")
    yield h
    logging.getLogger().removeHandler(h)


def test_handler_writes_rows_with_run_context(tmp_path, handler):
    with run_context("stocks", 7):
        logging.getLogger("t").warning("boom")
    rows = db.query_logs(db.connect(tmp_path / "t.db"), run_id=7)
    assert rows[0]["level"] == "WARNING" and rows[0]["market"] == "stocks" and rows[0]["message"] == "boom"


def test_level_is_minimum_and_search(tmp_path, handler):
    log = logging.getLogger("t")
    log.info("hello")
    log.warning("boom")
    log.error("bad thing")
    conn = db.connect(tmp_path / "t.db")
    assert {r["message"] for r in db.query_logs(conn, level="WARNING")} >= {"boom", "bad thing"}
    assert "hello" not in {r["message"] for r in db.query_logs(conn, level="WARNING")}
    assert [r["message"] for r in db.query_logs(conn, q="BOO")] == ["boom"]
    ids = [r["id"] for r in db.query_logs(conn)]
    assert ids == sorted(ids, reverse=True)
    assert db.query_logs(conn, before_id=ids[0])[0]["id"] < ids[0]


def test_traceback_stored_for_exceptions(tmp_path, handler):
    try:
        raise ZeroDivisionError("division by zero")
    except ZeroDivisionError:
        logging.getLogger("t").exception("failed")
    row = db.query_logs(db.connect(tmp_path / "t.db"), level="ERROR")[0]
    assert "ZeroDivisionError" in row["traceback"]


def test_concurrent_threads(tmp_path, handler):
    def work(k):
        for i in range(50):
            logging.getLogger("t").info("t%s-%s", k, i)

    ts = [threading.Thread(target=work, args=(k,)) for k in range(8)]
    for t in ts:
        t.start()
    for t in ts:
        t.join()
    rows = db.query_logs(db.connect(tmp_path / "t.db"), q="t", limit=1000)
    assert len([r for r in rows if r["logger"] == "t"]) == 400


def test_handler_never_raises_on_db_error(tmp_path, monkeypatch):
    blocker = tmp_path / "file"
    blocker.write_text("x")
    h = DbLogHandler(blocker / "sub" / "t.db")
    monkeypatch.setattr(logging, "raiseExceptions", False)
    rec = logging.LogRecord("t", logging.ERROR, __file__, 1, "msg", None, None)
    h.emit(rec)  # must not raise


def test_prune_removes_old_rows(tmp_path, handler):
    logging.getLogger("t").info("new")
    conn = db.connect(tmp_path / "t.db")
    old = (datetime.now(UTC) - timedelta(days=40)).isoformat()
    conn.execute("INSERT INTO logs(ts, level, logger, message) VALUES (?, 'INFO', 't', 'old')", (old,))
    conn.commit()
    assert db.prune_logs(conn, 30) == 1
    assert [r["message"] for r in db.query_logs(conn, q="old")] == []


def test_uvicorn_errors_are_captured_even_without_propagation(tmp_path):
    uv_parent = logging.getLogger("uvicorn")
    uv_parent.propagate = False  # how uvicorn configures itself
    h = install_logging(tmp_path / "t.db")
    try:
        logging.getLogger("uvicorn.error").error("Exception in ASGI application")
        rows = db.query_logs(db.connect(tmp_path / "t.db"), q="ASGI")
        assert len(rows) == 1
    finally:
        for name in ("", "uvicorn.error"):
            lg = logging.getLogger(name)
            for x in list(lg.handlers):
                if isinstance(x, DbLogHandler):
                    lg.removeHandler(x)
        uv_parent.propagate = True


def test_source_failure_logged_once_per_run(tmp_path, handler):
    from app.providers import base

    with run_context("stocks", 11):
        for _ in range(5):
            base.record_failure("yahoo", "HTTPError 429")
    rows = [r for r in db.query_logs(db.connect(tmp_path / "t.db"), run_id=11) if "yahoo" in r["message"]]
    assert len(rows) == 1 and rows[0]["level"] == "WARNING"
