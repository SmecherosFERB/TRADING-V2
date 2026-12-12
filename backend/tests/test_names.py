from datetime import date

from fastapi.testclient import TestClient

from app import db
from app.api import create_app
from app.scheduler import Runner
from tests.test_db import make_signal


def test_names_roundtrip_and_update(tmp_path):
    conn = db.connect(tmp_path / "t.db")
    db.put_names(conn, "stocks", {"ATRC": "AtriCure, Inc.", "NVDA": "NVIDIA Corporation"})
    db.put_names(conn, "crypto", {"BTC": "Bitcoin"})
    assert db.get_names(conn, "stocks", ["ATRC", "NVDA", "ZZZ"]) == {"ATRC": "AtriCure, Inc.", "NVDA": "NVIDIA Corporation"}
    db.put_names(conn, "stocks", {"ATRC": "AtriCure Inc"})
    assert db.get_names(conn, "stocks", ["ATRC"]) == {"ATRC": "AtriCure Inc"}
    assert db.get_names(conn, "crypto", ["ATRC"]) == {}


def test_signals_and_detail_carry_the_name_and_a_missing_one_is_looked_up_once(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr("app.api.lookup_name", lambda s, m: calls.append(s) or {"BBB": "Bravo Holdings Corp."}.get(s))
    client = TestClient(create_app(data_dir=tmp_path, start_scheduler=False, runner=Runner(lambda m: None)))
    conn = db.connect(tmp_path / "trading.db")
    run = db.start_run(conn, "stocks", date(2026, 12, 1))
    a = db.upsert_signal(conn, run, make_signal("AAA"))
    b = db.upsert_signal(conn, run, make_signal("BBB"))
    db.put_names(conn, "stocks", {"AAA": "Alpha Inc."})
    rows = {s["symbol"]: s for s in client.get("/api/signals").json()}
    assert rows["AAA"]["name"] == "Alpha Inc." and rows["BBB"]["name"] is None     # the list never waits on the network
    assert calls == []
    assert client.get(f"/api/signals/{b}").json()["name"] == "Bravo Holdings Corp."  # the page looks it up …
    assert client.get(f"/api/signals/{b}").json()["name"] == "Bravo Holdings Corp."
    assert calls == ["BBB"]                                                          # … once, then it is stored
    assert client.get(f"/api/signals/{a}").json()["name"] == "Alpha Inc."


def test_pipeline_saves_names_for_the_day_signals(tmp_path, monkeypatch):
    from app.config import set_overrides
    from app.engine.pipeline import run_market
    from tests.engine.test_pipeline import BASE, ctx

    set_overrides(BASE)   # the fake BRK 52-week-high signal (that setup is off for stocks by default)

    monkeypatch.setattr("app.engine.pipeline.lookup_name", lambda s, m: f"{s} Company")
    c = ctx(tmp_path)
    run_market("stocks", c)
    syms = {s["symbol"] for s in db.list_signals(c.conn)}
    assert syms and db.get_names(c.conn, "stocks", sorted(syms)) == {s: f"{s} Company" for s in syms}


def test_positions_and_tracked_trades_carry_names(tmp_path):
    client = TestClient(create_app(data_dir=tmp_path, start_scheduler=False, runner=Runner(lambda m: None)))
    conn = db.connect(tmp_path / "trading.db")
    run = db.start_run(conn, "stocks", date(2026, 12, 1))
    sid = db.upsert_signal(conn, run, make_signal("AAA"))
    db.put_names(conn, "stocks", {"AAA": "Alpha Inc."})
    db.add_position(conn, db.get_signal(conn, sid), 100.0, 1, date(2026, 12, 2), "Tech")
    assert client.get("/api/positions").json()["open"][0]["name"] == "Alpha Inc."
    trades = client.get("/api/stats/trades").json()
    assert all(t.get("name") == "Alpha Inc." for t in trades if t["symbol"] == "AAA")
