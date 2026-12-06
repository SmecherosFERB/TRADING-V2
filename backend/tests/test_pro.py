"""Crypto Pro: its own database and API, separate from the main app."""
import json

import pytest
from fastapi.testclient import TestClient

from app.api import create_app
from app.pro.store import ProStore
from app.scheduler import Runner


def trade(i, pnl, partial=False, exit_time=None):
    return {"id": f"pos{i}", "partial": partial, "manual": False, "symbol": "BTCUSDT", "interval": "5m", "direction": 1,
            "leverage": 40, "entryPrice": 100.0, "entryTime": 1_700_000_000_000 + i * 1000, "exitPrice": 101.0,
            "exitTime": exit_time or 1_700_000_100_000 + i * 1000, "reason": "TP1" if partial else "TP2", "size": 1.0,
            "margin": 10.0, "initialMargin": 10.0, "fee": 0.1, "pnl": pnl, "tradePnl": pnl, "pnlPct": pnl * 10,
            "balanceAfter": 1000 + pnl}


def sim(history):
    return {"balance": 1000, "position": None, "history": history, "netDeposits": 0, "riskResetAt": 0}


def test_trades_are_kept_forever_even_when_the_browser_trims_its_history(tmp_path):
    s = ProStore(tmp_path / "crypto_pro.db")
    s.save_state("sim", sim([trade(1, 5.0), trade(2, -3.0)]))
    s.save_state("sim", sim([trade(2, -3.0), trade(3, 2.0)]))           # the browser dropped trade 1
    trades = s.list_trades()
    assert [t["id"] for t in trades] == ["pos3", "pos2", "pos1"]        # newest first, nothing lost or doubled
    assert s.stats()["n"] == 3 and s.stats()["total_pnl"] == pytest.approx(4.0)
    assert s.stats()["win_rate"] == pytest.approx(2 / 3)


def test_partial_closes_are_stored_but_counted_inside_their_trade(tmp_path):
    s = ProStore(tmp_path / "p.db")
    s.save_state("sim", sim([trade(1, 2.0, partial=True, exit_time=1_700_000_050_000), trade(1, 6.0)]))
    assert len(s.list_trades(include_partial=True)) == 2 and s.stats()["n"] == 1


def test_signals_are_upserted_and_state_round_trips(tmp_path):
    s = ProStore(tmp_path / "p.db")
    sig = {"id": "BTCUSDT-5m-1", "symbol": "BTCUSDT", "interval": "5m", "decision": "CUMPĂRĂ", "direction": 1,
           "entryPrice": 100, "entryTime": 1, "sl": 99, "tp1": 101, "tp2": 103, "confidence": 70, "score": 2.5,
           "status": "OPEN", "exitPrice": None, "exitTime": None, "exitReason": None}
    s.save_state("signals", [sig])
    s.save_state("signals", [{**sig, "status": "TP2", "exitPrice": 103, "exitTime": 5, "exitReason": "TP2"}])
    sigs = s.list_signals()
    assert len(sigs) == 1 and sigs[0]["status"] == "TP2" and sigs[0]["exit_price"] == 103
    s.save_state("settings", {"leverage": 10})
    assert s.get_state()["settings"]["leverage"] == 10


def test_unknown_state_keys_are_refused(tmp_path):
    with pytest.raises(KeyError):
        ProStore(tmp_path / "p.db").save_state("main_app_settings", {})


def test_api_uses_its_own_database_file(tmp_path):
    client = TestClient(create_app(data_dir=tmp_path, start_scheduler=False, runner=Runner(lambda m: None)))
    r = client.put("/api/pro/state/sim", content=json.dumps(sim([trade(1, 5.0)])), headers={"content-type": "application/json"})
    assert r.status_code == 200
    assert client.get("/api/pro/trades").json()["trades"][0]["id"] == "pos1"
    assert client.get("/api/pro/stats").json()["n"] == 1
    assert client.get("/api/pro/state").json()["sim"]["balance"] == 1000
    assert client.put("/api/pro/state/other", json={}).status_code == 404
    assert (tmp_path / "crypto_pro.db").exists()
    import sqlite3
    main = sqlite3.connect(tmp_path / "trading.db")
    assert not any("pro" in r[0] for r in main.execute("SELECT name FROM sqlite_master"))   # nothing in the main db


def test_every_save_gets_a_new_version_and_its_source(tmp_path):
    s = ProStore(tmp_path / "p.db")
    v1 = s.save_state("settings", {"leverage": 10}, source="brain")
    v2 = s.save_state("view", {"coin": "ETHUSDT", "tf": "15m", "running": True}, source="viewer")
    assert v2 > v1
    vs = s.versions()
    assert vs["settings"] == {"version": v1, "source": "brain"} and vs["view"] == {"version": v2, "source": "viewer"}


def test_brain_heartbeat(tmp_path, monkeypatch):
    s = ProStore(tmp_path / "p.db")
    assert s.brain_status()["alive"] is False
    s.heartbeat({"balance": 1000})
    st = s.brain_status()
    assert st["alive"] is True and st["info"]["balance"] == 1000
    import time as _time

    later = _time.time() + 120
    monkeypatch.setattr("app.pro.store.time.time", lambda: later)
    assert s.brain_status()["alive"] is False                       # no heartbeat for 2 minutes


def test_api_versions_heartbeat_and_source_header(tmp_path):
    client = TestClient(create_app(data_dir=tmp_path, start_scheduler=False, runner=Runner(lambda m: None)))
    r = client.put("/api/pro/state/view", json={"coin": "SOLUSDT", "tf": "5m", "running": True}, headers={"x-pro-source": "viewer"})
    assert r.json()["version"] >= 1
    assert client.get("/api/pro/versions").json()["view"]["source"] == "viewer"
    assert client.get("/api/pro/brain").json()["alive"] is False
    client.post("/api/pro/heartbeat", json={"balance": 999})
    assert client.get("/api/pro/brain").json()["alive"] is True
