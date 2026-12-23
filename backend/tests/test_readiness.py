"""Go-live checklist (2026-12-23, G8): all required items from your own data, or "keep paper trading"."""
import json
from datetime import date, timedelta

import pytest

from app import db
from app.config import set_overrides
from app.engine.readiness import readiness
from app.store import BarStore
from tests.test_db import make_signal


def setup_db(tmp_path):
    return db.connect(tmp_path / "t.db"), BarStore(tmp_path / "bars")


def test_a_fresh_install_is_not_ready_and_says_what_is_missing(tmp_path):
    conn, store = setup_db(tmp_path)
    r = readiness(conn, store, today=date(2026, 12, 23))
    by = {i["id"]: i for i in r["items"]}
    assert r["ready"] is False and r["passed"] < r["required"]
    assert by["paper_on"]["ok"] is False and by["time"]["detail"] == "no paper fill yet"
    assert by["journal"]["ok"] is True and by["health"]["ok"] is True          # nothing wrong yet
    assert by["live"]["detail"] == "0 of 30 closed live trades"
    assert by["costs"]["ok"] is True                                            # the defaults are the tested costs
    set_overrides({"costs.fx_pct": 0.15})                                       # a broker converting currency each way
    try:
        c = {i["id"]: i for i in readiness(conn, store, today=date(2026, 12, 23))["items"]}["costs"]
    finally:
        set_overrides({})
    assert c["ok"] is False and c["detail"].startswith("stocks 0.40% (tested 0.1%)")


def test_everything_in_place_is_ready(tmp_path):
    conn, store = setup_db(tmp_path)
    set_overrides({"alpaca.enabled": True, "alpaca.auto": True, "alpaca.portfolios": True,
                   "alpaca.key_id": "K", "alpaca.secret": "S"})
    try:
        first = date(2026, 9, 1)
        for i in range(30):                                                    # 30 fills, slippage 0.02% each
            fill = {"slippage_pct": 0.02, "slippage_r": 0.004, "filled_at": (first + timedelta(days=i)).isoformat()}
            conn.execute("INSERT INTO alpaca_orders(signal_id, symbol, status, json, updated_at) VALUES (?,?,?,?,?)",
                         (1000 + i, "AAA", "sent", json.dumps({"fill": fill}), "x"))
        run = db.start_run(conn, "stocks", date(2026, 11, 2))
        for i in range(30):                                                    # 30 closed live trades averaging +0.3R
            sid = db.upsert_signal(conn, run, make_signal(f"L{i}", d=date(2026, 11, 2)))
            conn.execute("UPDATE outcomes SET state='target', r=? WHERE signal_id=?", (0.3, sid))
        conn.commit()
        r = readiness(conn, store, today=date(2026, 12, 23))
    finally:
        set_overrides({})
    by = {i["id"]: i for i in r["items"]}
    assert by["time"]["ok"] and by["fills"]["ok"] and by["slippage"]["ok"] and by["live"]["ok"], by
    assert r["ready"] is True and r["passed"] == r["required"]


@pytest.mark.shipped
def test_with_money_only_on_the_portfolios_their_own_record_is_what_counts(tmp_path, monkeypatch):
    from app import alpaca_portfolios as ap
    conn, store = setup_db(tmp_path)
    acc = {"days": 40, "total_return": 0.02}
    monkeypatch.setattr("app.engine.portfolio_track.live_account", lambda conn, store: acc)
    set_overrides({"alpaca.enabled": True, "alpaca.portfolios": True, "alpaca.key_id": "K", "alpaca.secret": "S"})
    conn.execute(ap.DDL_ORDERS)
    for i in range(15):
        conn.execute("INSERT INTO alpaca_portfolio_orders(client_order_id, key, symbol, market, side, qty, planned, sent_at, status, filled_qty,"
                     " price, filled_at, reference) VALUES (?,'core_book','SPY','stocks','buy',1,600,'x','filled',1,600.12,?,600)",
                     (f"o{i}", (date(2026, 9, 1) + timedelta(days=i)).isoformat()))
    by = {i["id"]: i for i in readiness(conn, store, today=date(2026, 12, 23))["items"]}
    assert by["paper_on"]["ok"] and by["fills"]["detail"] == "15 of 15" and by["slippage"]["ok"]
    assert by["live"]["label"] == "Live portfolio results above zero" and by["live"]["detail"] == "+2.0% in 40 days (needs 90)"
    acc["days"] = 91
    assert readiness(conn, store, today=date(2026, 12, 23))["ready"] is True


def test_the_checklist_is_served_by_the_api(tmp_path):
    from fastapi.testclient import TestClient

    from app.api import create_app
    from app.scheduler import Runner

    client = TestClient(create_app(data_dir=tmp_path, start_scheduler=False, runner=Runner(lambda m: None)))
    d = client.get("/api/readiness").json()
    assert d["ready"] is False and d["required"] == 9 and len(d["items"]) == 10
