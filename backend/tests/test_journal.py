"""Tamper-proof signal journal (design 2026-12-23, G1): append-only, every entry chained by SHA-256."""
import sqlite3
from datetime import date

import pytest

from app import db
from app.models import TradeOutcome
from tests.test_db import make_signal


def test_each_new_signal_and_each_closed_outcome_is_journaled_once_and_the_chain_verifies(tmp_path):
    conn = db.connect(tmp_path / "t.db")
    run = db.start_run(conn, "stocks", date(2026, 12, 1))
    sid = db.upsert_signal(conn, run, make_signal("AAA"))
    db.upsert_signal(conn, run, make_signal("AAA"))                      # same content again: no new entry
    db.upsert_signal(conn, run, make_signal("BBB"))
    db.update_outcome(conn, sid, TradeOutcome("open", date(2026, 12, 2), 100.0, None, None, None, 0.2, -0.1, 1))
    db.update_outcome(conn, sid, TradeOutcome("target", date(2026, 12, 2), 100.0, date(2026, 12, 8), 110.2, 2.0, 2.1, -0.1, 5))
    db.update_outcome(conn, sid, TradeOutcome("target", date(2026, 12, 2), 100.0, date(2026, 12, 8), 110.2, 2.0, 2.1, -0.1, 5))
    rows = db.journal(conn)
    assert [(r["kind"], r["payload"]["symbol"]) for r in rows] == [("signal", "AAA"), ("signal", "BBB"), ("outcome", "AAA")]
    assert rows[0]["payload"]["entry"] == 100.0 and rows[2]["payload"]["r"] == 2.0
    assert rows[1]["prev_hash"] == rows[0]["hash"] and len(rows[0]["hash"]) == 64
    v = db.verify_journal(conn)
    assert v["ok"] is True and v["n"] == 3 and v["broken_at"] is None


def test_the_journal_cannot_be_edited_or_deleted_and_a_forged_row_breaks_the_chain(tmp_path):
    conn = db.connect(tmp_path / "t.db")
    run = db.start_run(conn, "stocks", date(2026, 12, 1))
    db.upsert_signal(conn, run, make_signal("AAA"))
    db.upsert_signal(conn, run, make_signal("BBB"))
    with pytest.raises(sqlite3.DatabaseError, match="append-only"):
        conn.execute("UPDATE journal SET payload='{}' WHERE id=1")
    with pytest.raises(sqlite3.DatabaseError, match="append-only"):
        conn.execute("DELETE FROM journal")
    conn.execute("DROP TRIGGER journal_no_update")                      # someone with file access goes around it…
    conn.execute("UPDATE journal SET payload=replace(payload, '100.0', '99.0') WHERE id=1")
    v = db.verify_journal(conn)
    assert v["ok"] is False and v["broken_at"] == 1                     # … and the chain shows where


def test_the_journal_is_verified_and_exported_through_the_api(tmp_path):
    from fastapi.testclient import TestClient

    from app.api import create_app
    from app.scheduler import Runner

    client = TestClient(create_app(data_dir=tmp_path, start_scheduler=False, runner=Runner(lambda m: None)))
    conn = db.connect(tmp_path / "trading.db")
    run = db.start_run(conn, "stocks", date(2026, 12, 1))
    db.upsert_signal(conn, run, make_signal("AAA"))
    v = client.get("/api/journal/verify").json()
    assert v["ok"] is True and v["n"] == 1 and len(v["last_hash"]) == 64
    csv_text = client.get("/api/journal.csv").text
    assert csv_text.splitlines()[0].startswith("id,time_utc,kind") and ",AAA," in csv_text.splitlines()[1]
