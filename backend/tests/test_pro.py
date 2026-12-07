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


# ---- stats from the database: what works and what doesn't --------------------------------------------------------
def ctx_trade(i, pnl, *, symbol="BTCUSDT", direction=1, reason="TP2", hour_utc=10, fee=0.5, **ctx):
    t = trade(i, pnl)
    entry = 1_764_547_200_000 + hour_utc * 3_600_000 + i  # 2025-12-01 00:00 UTC + hour
    t.update(symbol=symbol, direction=direction, reason=reason, entryTime=entry, exitTime=entry + 600_000 + i, fee=fee)
    t.update(ctx)
    return t


def test_breakdown_summary_says_what_win_rate_breaks_even(tmp_path):
    s = ProStore(tmp_path / "p.db")
    s.save_state("sim", sim([ctx_trade(1, 2), ctx_trade(2, 2), ctx_trade(3, 2), ctx_trade(4, -4), ctx_trade(5, -4)]))
    b = s.breakdown()["summary"]
    assert b["n"] == 5 and b["wins"] == 3 and b["win_rate"] == pytest.approx(0.6)
    assert b["avg_win"] == pytest.approx(2) and b["avg_loss"] == pytest.approx(4)
    assert b["breakeven_win_rate"] == pytest.approx(4 / 6)       # wins pay half of what losses cost
    assert b["expectancy"] == pytest.approx(-0.4) and b["total_fees"] == pytest.approx(2.5)
    assert b["avg_r"] is None                                   # old trades without the risk amount


def test_breakdown_without_losses_or_trades(tmp_path):
    s = ProStore(tmp_path / "p.db")
    assert s.breakdown()["summary"]["n"] == 0 and s.breakdown()["groups"]["coin"] == []
    s.save_state("sim", sim([ctx_trade(1, 2)]))
    assert s.breakdown()["summary"]["breakeven_win_rate"] is None


def test_breakdown_groups_by_coin_side_hour_reason_confidence_regime_and_mode(tmp_path):
    s = ProStore(tmp_path / "p.db")
    s.save_state("sim", sim([
        ctx_trade(1, 3, symbol="ETHUSDT", direction=-1, reason="TP1", hour_utc=1, confidence=72, regime="Risk-off",
                  riskAmt=1.5, scan=True),
        ctx_trade(2, -1, symbol="ETHUSDT", direction=1, reason="SL", hour_utc=13, confidence=58, regime="Risk-off",
                  riskAmt=1.0, scan=True),
        ctx_trade(3, -2, hour_utc=13, confidence=81, regime="Neutral", riskAmt=2.0),
        {**ctx_trade(4, 1, hour_utc=22), "manual": True},
    ]))
    g = s.breakdown(tz="Europe/Bucharest")["groups"]   # UTC+2 in December
    row = lambda name, key: next(r for r in g[name] if r["key"] == key)  # noqa: E731
    assert row("coin", "ETH")["n"] == 2 and row("coin", "ETH")["total_pnl"] == pytest.approx(2)
    assert row("side", "Short")["win_rate"] == 1 and row("side", "Long")["n"] == 3
    assert [r["key"] for r in g["hour"]] == ["00–04", "12–16"]   # 01→03, 22→00 next day; 13→15 (x2)
    assert row("hour", "12–16")["n"] == 2 and row("hour", "00–04")["n"] == 2
    assert row("reason", "SL")["total_pnl"] == pytest.approx(-1)
    assert [r["key"] for r in g["confidence"]] == ["55–65%", "65–75%", "75%+", "unknown"]
    assert row("regime", "Risk-off")["avg_r"] == pytest.approx((3 / 1.5 + -1 / 1.0) / 2)
    assert row("mode", "Multi-coin scan")["n"] == 2 and row("mode", "Manual")["n"] == 1 and row("mode", "Single coin")["n"] == 1
    assert all(r["small"] for r in g["coin"])                # under 20 trades: not enough to judge


def test_api_breakdown(tmp_path):
    client = TestClient(create_app(data_dir=tmp_path, start_scheduler=False, runner=Runner(lambda m: None)))
    client.put("/api/pro/state/sim", json=sim([ctx_trade(1, 2), ctx_trade(2, -1)]))
    r = client.get("/api/pro/breakdown").json()
    assert r["summary"]["n"] == 2 and {"coin", "side", "hour", "reason", "confidence", "regime", "mode"} <= r["groups"].keys()


def test_crypto_pro_can_be_switched_off_in_admin_advanced_settings(tmp_path):
    client = TestClient(create_app(data_dir=tmp_path, start_scheduler=False, runner=Runner(lambda m: None)))
    field = next(f for f in client.get("/api/admin/settings").json() if f["key"] == "crypto_pro.enabled")
    assert field["type"] == "bool" and field["value"] is True
    assert client.get("/api/pro/enabled").json() == {"enabled": True}
    assert client.put("/api/admin/settings", json={"crypto_pro.enabled": False}).status_code == 200
    assert client.get("/api/pro/enabled").json() == {"enabled": False}
    client.delete("/api/admin/settings/crypto_pro.enabled")
    assert client.get("/api/pro/enabled").json() == {"enabled": True}
