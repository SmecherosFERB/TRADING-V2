from datetime import date

import pandas as pd
import pytest

from app import db
from app.engine.tracker import update_outcomes
from app.store import BarStore
from tests.test_db import make_signal


def _bars(rows, start="2026-11-27"):
    idx = pd.bdate_range(start, periods=len(rows), name="date")
    df = pd.DataFrame(rows, columns=["open", "high", "low", "close"], index=idx, dtype=float)
    df["volume"] = 1e6
    return df


def test_tracker_closes_target_and_keeps_open(tmp_path):
    conn = db.connect(tmp_path / "t.db")
    store = BarStore(tmp_path / "bars")
    run = db.start_run(conn, "stocks", date(2026, 11, 27))
    # signal date = first bar; next_open entry 100, stop 94.9 -> target 110.2
    a = db.upsert_signal(conn, run, make_signal("AAA", d=date(2026, 11, 27), entry_type="next_open"))
    b = db.upsert_signal(conn, run, make_signal("BBB", d=date(2026, 11, 27), entry_type="next_open"))
    store.save("stocks", "AAA", _bars([(99, 100, 98, 99), (100, 101, 99, 100), (101, 112, 100, 111)]))
    store.save("stocks", "BBB", _bars([(99, 100, 98, 99), (100, 101, 99, 100), (100, 103, 98, 102)]))
    changed = update_outcomes(conn, store, {"stocks": 0.001, "crypto": 0.002})
    assert changed == 2
    assert db.get_signal(conn, a)["outcome"]["state"] == "target"
    ob = db.get_signal(conn, b)["outcome"]
    assert ob["state"] == "open" and ob["entry_price"] == 100
    assert {o["signal_id"] for o in db.open_outcomes(conn)} == {b}


def test_tracker_ignores_missing_bars(tmp_path):
    conn = db.connect(tmp_path / "t.db")
    run = db.start_run(conn, "stocks", date(2026, 11, 27))
    db.upsert_signal(conn, run, make_signal("ZZZ", d=date(2026, 11, 27)))
    assert update_outcomes(conn, BarStore(tmp_path / "bars"), {"stocks": 0.001, "crypto": 0.002}) == 0


def test_tracker_uses_plan_target_price(tmp_path):
    conn = db.connect(tmp_path / "t.db")
    store = BarStore(tmp_path / "bars")
    run = db.start_run(conn, "stocks", date(2026, 11, 27))
    # plan: entry 100, stop 94.9, target_2r 110.2. Next open 103 -> entry-relative target would be 119.2
    sid = db.upsert_signal(conn, run, make_signal("AAA", d=date(2026, 11, 27), entry_type="next_open"))
    store.save("stocks", "AAA", _bars([(99, 100, 98, 99), (103, 104, 102, 103), (103, 111, 102, 110)]))
    update_outcomes(conn, store, {"stocks": 0.001, "crypto": 0.002})
    o = db.get_signal(conn, sid)["outcome"]
    assert o["state"] == "target" and o["exit_price"] == pytest.approx(110.2)


def test_tracker_uses_stored_exit_mode(tmp_path):
    from app.config import set_overrides

    conn = db.connect(tmp_path / "t.db")
    store = BarStore(tmp_path / "bars")
    run = db.start_run(conn, "stocks", date(2026, 11, 27))
    a = db.upsert_signal(conn, run, make_signal("AAA", d=date(2026, 11, 27), entry_type="next_open"))
    set_overrides({"plan.exit_mode": "trail_ema20"})  # changed after the signal was stored (as fixed)
    store.save("stocks", "AAA", _bars([(99, 100, 98, 99), (100, 101, 99, 100), (101, 112, 100, 111)]))
    update_outcomes(conn, store, {"stocks": 0.001, "crypto": 0.002})
    assert db.get_signal(conn, a)["outcome"]["state"] == "target"  # fixed rules, not trailing
