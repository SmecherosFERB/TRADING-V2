from datetime import date

import pytest
from fastapi.testclient import TestClient

from app import db
from app.api import create_app
from app.scheduler import Runner
from tests.test_db import make_signal


@pytest.fixture
def setup(tmp_path, monkeypatch):
    monkeypatch.setattr("app.api.fetch_profile", lambda s: {"sector": "Technology"})
    app = create_app(data_dir=tmp_path, start_scheduler=False, runner=Runner(lambda market: None))
    conn = db.connect(tmp_path / "trading.db")
    run = db.start_run(conn, "stocks", date(2026, 12, 1))
    ids = [db.upsert_signal(conn, run, make_signal(s)) for s in ("AAA", "BBB")]
    return TestClient(app), conn, ids


def test_add_list_close_roundtrip(setup):
    client, conn, (a, _b) = setup
    r = client.post("/api/positions", json={"signal_id": a, "entry": 100.5, "qty": 19, "opened_at": "2026-12-02"})
    assert r.status_code == 200
    pid = r.json()["id"]
    data = client.get("/api/positions").json()
    o = data["open"][0]
    assert o["symbol"] == "AAA" and o["initial_stop"] == 94.9 and o["target"] == 110.2 and o["sector"] == "Technology"
    assert data["risk"]["open_risk"] == pytest.approx((100.5 - 94.9) * 19, abs=0.01)
    assert data["risk"]["max_pct"] == 6 and data["risk"]["positions"] == 1
    assert client.patch(f"/api/positions/{pid}", json={"stop": 99.0}).json()["stop"] == 99.0
    assert client.patch(f"/api/positions/{pid}", json={"stop": 0}).status_code == 422
    c = client.post(f"/api/positions/{pid}/close", json={"exit_price": 110.2, "closed_at": "2026-12-08"})
    assert c.status_code == 200
    data = client.get("/api/positions").json()
    assert data["open"] == [] and data["closed"][0]["r_now"] > 0 and data["summary"]["n"] == 1


def test_add_errors(setup):
    client, conn, (a, b) = setup
    body = {"signal_id": a, "entry": 100, "qty": 10, "opened_at": "2026-12-02"}
    assert client.post("/api/positions", json=body).status_code == 200
    r = client.post("/api/positions", json=body)
    assert r.status_code == 409 and r.json()["detail"] == "Position already recorded for this signal"
    assert client.post("/api/positions", json={**body, "signal_id": 999}).status_code == 404
    assert client.post("/api/positions", json={**body, "signal_id": b, "qty": 0}).status_code == 422


def test_duplicate_symbol_conflict(setup):
    client, conn, (a, _b) = setup
    run = db.start_run(conn, "stocks", date(2026, 12, 2))
    other = db.upsert_signal(conn, run, make_signal("AAA", d=date(2026, 12, 2)))
    client.post("/api/positions", json={"signal_id": a, "entry": 100, "qty": 10, "opened_at": "2026-12-02"})
    r = client.post("/api/positions", json={"signal_id": other, "entry": 100, "qty": 10, "opened_at": "2026-12-03"})
    assert r.status_code == 409 and r.json()["detail"] == "Already holding AAA"


def test_signals_have_action_now(setup):
    client, conn, (a, _b) = setup
    rows = client.get("/api/signals").json()
    assert {r["action_now"]["action"] for r in rows} == {"buy"}
    client.post("/api/positions", json={"signal_id": a, "entry": 100, "qty": 10, "opened_at": "2026-12-02"})
    detail = client.get(f"/api/signals/{a}").json()
    assert detail["action_now"] == {"action": "wait", "qty": 0, "risk_amount": 0.0, "reasons": ["Already holding AAA"]}


def test_dismiss_alert_and_close_clears_action_needed(setup):
    client, conn, (a, _b) = setup
    pid = client.post("/api/positions", json={"signal_id": a, "entry": 100, "qty": 10, "opened_at": "2026-12-02"}).json()["id"]
    db.add_alert(conn, pid, {"kind": "bad_news", "key": "k", "level": "review", "text": "Review — news"})
    aid = client.get("/api/positions").json()["open"][0]["alerts"][0]["id"]
    assert client.post(f"/api/positions/{pid}/alerts/{aid}/dismiss").status_code == 200
    assert client.get("/api/positions").json()["open"][0]["alerts"] == []
    db.add_alert(conn, pid, {"kind": "offering", "key": "k2", "level": "sell", "text": "SELL — share offering"})
    client.post(f"/api/positions/{pid}/close", json={"exit_price": 101, "closed_at": "2026-12-04"})
    assert client.get("/api/positions").json()["open"] == []



def test_entry_and_date_validation(setup):
    client, conn, (a, _b) = setup
    body = {"signal_id": a, "entry": 94.0, "qty": 10, "opened_at": "2026-12-02"}
    r = client.post("/api/positions", json=body)
    assert r.status_code == 422 and r.json()["detail"] == "Entry must be above the stop (94.90)"
    r = client.post("/api/positions", json={**body, "entry": 100, "opened_at": "2026-11-20"})
    assert r.status_code == 422 and r.json()["detail"] == "The buy date cannot be before the signal date (2026-12-01)"
    r = client.post("/api/positions", json={**body, "entry": 100, "opened_at": "2099-01-01"})
    assert r.status_code == 422 and r.json()["detail"] == "The buy date cannot be in the future"


def test_delete_mistaken_position(setup):
    client, conn, (a, _b) = setup
    pid = client.post("/api/positions", json={"signal_id": a, "entry": 100, "qty": 10, "opened_at": "2026-12-02"}).json()["id"]
    db.add_alert(conn, pid, {"kind": "bad_news", "key": "k", "level": "review", "text": "x"})
    assert client.delete(f"/api/positions/{pid}").status_code == 200
    assert client.get("/api/positions").json()["open"] == []
    assert client.post("/api/positions", json={"signal_id": a, "entry": 100, "qty": 10, "opened_at": "2026-12-02"}).status_code == 200
    assert client.delete("/api/positions/999").status_code == 404
