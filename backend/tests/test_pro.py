"""Crypto Pro: its own database and API, separate from the main app."""
import json
import shutil
import subprocess
from pathlib import Path

import numpy as np
import pytest
from fastapi.testclient import TestClient

from app.api import create_app
from app.pro.store import ProStore, UnknownBot
from app.scheduler import Runner


def trade(i, pnl, partial=False, exit_time=None):
    return {"id": f"pos{i}", "partial": partial, "manual": False, "symbol": "BTCUSDT", "interval": "5m", "direction": 1,
            "leverage": 40, "entryPrice": 100.0, "entryTime": 1_700_000_000_000 + i * 1000, "exitPrice": 101.0,
            "exitTime": exit_time or 1_700_000_100_000 + i * 1000, "reason": "TP1" if partial else "TP2", "size": 1.0,
            "margin": 10.0, "initialMargin": 10.0, "fee": 0.1, "pnl": pnl, "tradePnl": pnl, "pnlPct": pnl * 10,
            "balanceAfter": 1000 + pnl}


def new_store(path):
    s = ProStore(path)
    return s, s.create_bot("Test bot")["id"]


def sim(history):
    return {"balance": 1000, "position": None, "history": history, "netDeposits": 0, "riskResetAt": 0}


def test_trades_are_kept_forever_even_when_the_browser_trims_its_history(tmp_path):
    s, b = new_store(tmp_path / "crypto_pro.db")
    s.save_state(b, "sim", sim([trade(1, 5.0), trade(2, -3.0)]))
    s.save_state(b, "sim", sim([trade(2, -3.0), trade(3, 2.0)]))           # the browser dropped trade 1
    trades = s.list_trades(b)
    assert [t["id"] for t in trades] == ["pos3", "pos2", "pos1"]        # newest first, nothing lost or doubled
    assert s.stats(b)["n"] == 3 and s.stats(b)["total_pnl"] == pytest.approx(4.0)
    assert s.stats(b)["win_rate"] == pytest.approx(2 / 3)


def test_partial_closes_are_stored_but_counted_inside_their_trade(tmp_path):
    s, b = new_store(tmp_path / "p.db")
    s.save_state(b, "sim", sim([trade(1, 2.0, partial=True, exit_time=1_700_000_050_000), trade(1, 6.0)]))
    assert len(s.list_trades(b, include_partial=True)) == 2 and s.stats(b)["n"] == 1


def test_signals_are_upserted_and_state_round_trips(tmp_path):
    s, b = new_store(tmp_path / "p.db")
    sig = {"id": "BTCUSDT-5m-1", "symbol": "BTCUSDT", "interval": "5m", "decision": "CUMPĂRĂ", "direction": 1,
           "entryPrice": 100, "entryTime": 1, "sl": 99, "tp1": 101, "tp2": 103, "confidence": 70, "score": 2.5,
           "status": "OPEN", "exitPrice": None, "exitTime": None, "exitReason": None}
    s.save_state(b, "signals", [sig])
    s.save_state(b, "signals", [{**sig, "status": "TP2", "exitPrice": 103, "exitTime": 5, "exitReason": "TP2"}])
    sigs = s.list_signals(b)
    assert len(sigs) == 1 and sigs[0]["status"] == "TP2" and sigs[0]["exit_price"] == 103
    s.save_state(b, "settings", {"leverage": 10})
    assert s.get_state(b)["settings"]["leverage"] == 10


def test_unknown_state_keys_are_refused(tmp_path):
    with pytest.raises(KeyError):
        s, b = new_store(tmp_path / "p.db")
        s.save_state(b, "main_app_settings", {})


def api(tmp_path):
    return TestClient(create_app(data_dir=tmp_path, start_scheduler=False, runner=Runner(lambda m: None)))


def test_api_uses_its_own_database_file(tmp_path):
    client = api(tmp_path)
    b = "/api/pro/bots/" + client.post("/api/pro/bots", json={"name": "A"}).json()["id"]
    r = client.put(b + "/state/sim", content=json.dumps(sim([trade(1, 5.0)])), headers={"content-type": "application/json"})
    assert r.status_code == 200
    assert client.get(b + "/trades").json()["trades"][0]["id"] == "pos1"
    assert client.get(b + "/stats").json()["n"] == 1
    assert client.get(b + "/state").json()["sim"]["balance"] == 1000
    assert client.put(b + "/state/other", json={}).status_code == 404
    assert (tmp_path / "crypto_pro.db").exists()
    import sqlite3
    main = sqlite3.connect(tmp_path / "trading.db")
    assert not any("pro" in r[0] for r in main.execute("SELECT name FROM sqlite_master"))   # nothing in the main db


def test_every_save_gets_a_new_version_and_its_source(tmp_path):
    s, b = new_store(tmp_path / "p.db")
    v1 = s.save_state(b, "settings", {"leverage": 10}, source="brain")
    v2 = s.save_state(b, "view", {"coin": "ETHUSDT", "tf": "15m", "running": True}, source="viewer")
    assert v2 > v1
    vs = s.versions(b)
    assert vs["settings"] == {"version": v1, "source": "brain"} and vs["view"] == {"version": v2, "source": "viewer"}


def test_brain_heartbeat(tmp_path, monkeypatch):
    s, b = new_store(tmp_path / "p.db")
    assert s.brain_status(b)["alive"] is False
    s.heartbeat(b, {"balance": 1000})
    st = s.brain_status(b)
    assert st["alive"] is True and st["info"]["balance"] == 1000
    import time as _time

    later = _time.time() + 120
    monkeypatch.setattr("app.pro.store.time.time", lambda: later)
    assert s.brain_status(b)["alive"] is False                       # no heartbeat for 2 minutes


def test_api_versions_heartbeat_and_source_header(tmp_path):
    client = api(tmp_path)
    b = "/api/pro/bots/" + client.post("/api/pro/bots", json={"name": "A"}).json()["id"]
    r = client.put(b + "/state/view", json={"coin": "SOLUSDT", "tf": "5m", "running": True}, headers={"x-pro-source": "viewer"})
    assert r.json()["version"] >= 1
    assert client.get(b + "/versions").json()["view"]["source"] == "viewer"
    assert client.get(b + "/brain").json()["alive"] is False
    client.post(b + "/heartbeat", json={"balance": 999})
    assert client.get(b + "/brain").json()["alive"] is True


# ---- stats from the database: what works and what doesn't --------------------------------------------------------
def ctx_trade(i, pnl, *, symbol="BTCUSDT", direction=1, reason="TP2", hour_utc=10, fee=0.5, **ctx):
    t = trade(i, pnl)
    entry = 1_764_547_200_000 + hour_utc * 3_600_000 + i  # 2025-12-01 00:00 UTC + hour
    t.update(symbol=symbol, direction=direction, reason=reason, entryTime=entry, exitTime=entry + 600_000 + i, fee=fee)
    t.update(ctx)
    return t


def test_breakdown_summary_says_what_win_rate_breaks_even(tmp_path):
    s, b = new_store(tmp_path / "p.db")
    s.save_state(b, "sim", sim([ctx_trade(1, 2), ctx_trade(2, 2), ctx_trade(3, 2), ctx_trade(4, -4), ctx_trade(5, -4)]))
    b = s.breakdown(b)["summary"]
    assert b["n"] == 5 and b["wins"] == 3 and b["win_rate"] == pytest.approx(0.6)
    assert b["avg_win"] == pytest.approx(2) and b["avg_loss"] == pytest.approx(4)
    assert b["breakeven_win_rate"] == pytest.approx(4 / 6)       # wins pay half of what losses cost
    assert b["expectancy"] == pytest.approx(-0.4) and b["total_fees"] == pytest.approx(2.5)
    assert b["avg_r"] is None                                   # old trades without the risk amount


def test_breakdown_without_losses_or_trades(tmp_path):
    s, b = new_store(tmp_path / "p.db")
    assert s.breakdown(b)["summary"]["n"] == 0 and s.breakdown(b)["groups"]["coin"] == []
    s.save_state(b, "sim", sim([ctx_trade(1, 2)]))
    assert s.breakdown(b)["summary"]["breakeven_win_rate"] is None


def test_breakdown_groups_by_coin_side_hour_reason_confidence_regime_and_mode(tmp_path):
    s, b = new_store(tmp_path / "p.db")
    s.save_state(b, "sim", sim([
        ctx_trade(1, 3, symbol="ETHUSDT", direction=-1, reason="TP1", hour_utc=1, confidence=72, regime="Risk-off",
                  riskAmt=1.5, scan=True),
        ctx_trade(2, -1, symbol="ETHUSDT", direction=1, reason="SL", hour_utc=13, confidence=58, regime="Risk-off",
                  riskAmt=1.0, scan=True),
        ctx_trade(3, -2, hour_utc=13, confidence=81, regime="Neutral", riskAmt=2.0),
        {**ctx_trade(4, 1, hour_utc=22), "manual": True},
    ]))
    g = s.breakdown(b, tz="Europe/Bucharest")["groups"]   # UTC+2 in December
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
    b = "/api/pro/bots/" + client.post("/api/pro/bots", json={"name": "A"}).json()["id"]
    client.put(b + "/state/sim", json=sim([ctx_trade(1, 2), ctx_trade(2, -1)]))
    r = client.get(b + "/breakdown").json()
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


# ---- bots: separate Crypto Pros ---------------------------------------------------------------------------------
def test_bots_keep_their_data_apart(tmp_path):
    s = ProStore(tmp_path / "p.db")
    assert s.list_bots() == []                                   # no starting bots
    a = s.create_bot("Scalper")["id"]
    g = s.create_bot("Gold 15m", preset="gold_ma")["id"]
    assert a != g and a.startswith("scalper-") and g.startswith("gold-15m-")
    s.save_state(a, "sim", sim([trade(1, 5.0)]))
    s.save_state(g, "sim", sim([trade(1, -3.0)]))                # same trade id in another bot: kept apart
    assert s.stats(a)["total_pnl"] == pytest.approx(5) and s.stats(g)["total_pnl"] == pytest.approx(-3)
    s.heartbeat(a, {"coin": "BTCUSDT"})
    assert s.brain_status(a)["alive"] and not s.brain_status(g)["alive"]
    s.delete_bot(g)
    assert [b["id"] for b in s.list_bots()] == [a] and s.stats(a)["n"] == 1
    with pytest.raises(UnknownBot):
        s.get_state(g)


def test_new_bot_starts_from_its_preset_with_a_fresh_account(tmp_path):
    s = ProStore(tmp_path / "p.db")
    g = s.create_bot("Gold", preset="gold_ma")["id"]
    st = s.get_state(g)
    assert st["view"] == {"coin": "XAUUSD", "tf": "15m", "running": True}
    assert st["settings"]["strategy"] == "maCross" and st["settings"]["maSlow"] == 60 and st["settings"]["_v"] == 2
    assert st["sim"]["balance"] == 10000 and st["sim"]["history"] == [] and st["sim"]["position"] is None
    d = s.create_bot("Plain")["id"]
    assert s.get_state(d)["settings"] == {"_v": 2} and s.get_state(d)["sim"]["balance"] == 1000
    s.save_state(d, "settings", {"leverage": 7, "_v": 2})
    c = s.create_bot("Copy", copy_from=d)["id"]
    assert s.get_state(c)["settings"]["leverage"] == 7 and s.get_state(c)["sim"]["history"] == []
    with pytest.raises(KeyError):
        s.create_bot("X", preset="nope")


def test_the_single_crypto_pro_from_before_bots_becomes_a_bot(tmp_path):
    import sqlite3
    path = tmp_path / "crypto_pro.db"
    old = sqlite3.connect(path)
    old.executescript("""
      CREATE TABLE state (key TEXT PRIMARY KEY, json TEXT NOT NULL, updated_at TEXT NOT NULL,
                          version INTEGER NOT NULL DEFAULT 0, source TEXT NOT NULL DEFAULT '');
      CREATE TABLE trades (id TEXT NOT NULL, exit_time INTEGER NOT NULL, partial INTEGER NOT NULL, symbol TEXT,
        interval TEXT, direction INTEGER, leverage REAL, manual INTEGER, entry_price REAL, entry_time INTEGER,
        exit_price REAL, reason TEXT, size REAL, margin REAL, fee REAL, pnl REAL, trade_pnl REAL, pnl_pct REAL,
        balance_after REAL, raw TEXT NOT NULL, saved_at TEXT NOT NULL, PRIMARY KEY (id, exit_time, partial));
      CREATE TABLE signals (id TEXT PRIMARY KEY, symbol TEXT, interval TEXT, decision TEXT, direction INTEGER,
        entry_price REAL, entry_time INTEGER, sl REAL, tp1 REAL, tp2 REAL, confidence REAL, score REAL, status TEXT,
        exit_price REAL, exit_time INTEGER, exit_reason TEXT, raw TEXT NOT NULL, saved_at TEXT NOT NULL);
      CREATE TABLE brain (id INTEGER PRIMARY KEY, last_seen REAL NOT NULL, info TEXT NOT NULL);
    """)
    old.execute("INSERT INTO state VALUES ('sim', ?, 'x', 7, 'brain')", (json.dumps({"balance": 2021.73}),))
    t = trade(1, 4.0)
    old.execute("INSERT INTO trades(id, exit_time, partial, trade_pnl, raw, saved_at) VALUES ('pos1', ?, 0, 4.0, ?, 'x')",
                (t["exitTime"], json.dumps(t)))
    old.execute("INSERT INTO signals(id, raw, saved_at) VALUES ('sig1', '{}', 'x')")
    old.commit()
    old.close()
    s = ProStore(path)
    assert [(b["id"], b["name"]) for b in s.list_bots()] == [("main", "Crypto Pro")]
    assert s.get_state("main")["sim"]["balance"] == 2021.73 and s.versions("main")["sim"] == {"version": 7, "source": "brain"}
    assert s.stats("main")["n"] == 1 and s.list_signals("main")[0]["id"] == "sig1"
    tables = {r[0] for r in sqlite3.connect(path).execute("SELECT name FROM sqlite_master WHERE type='table'")}
    assert not {"state", "trades", "signals", "brain"} & tables
    assert len(ProStore(path).list_bots()) == 1                  # opening it again changes nothing


def test_api_bots(tmp_path):
    client = api(tmp_path)
    assert client.get("/api/pro/bots").json() == []
    assert {p["id"] for p in client.get("/api/pro/presets").json()} == {"slow_trend", "default", "gold_ma"}
    g = client.post("/api/pro/bots", json={"name": "Gold", "preset": "gold_ma"})
    assert g.status_code == 201
    gid = g.json()["id"]
    assert client.post("/api/pro/bots", json={"name": "X", "preset": "nope"}).status_code == 422
    assert client.post("/api/pro/bots", json={"name": "X", "copy_from": "nope"}).status_code == 404
    row = client.get("/api/pro/bots").json()[0]
    assert row["coin"] == "XAUUSD" and row["balance"] == 10000 and row["brain"]["alive"] is False and row["stats"]["n"] == 0
    assert client.patch(f"/api/pro/bots/{gid}", json={"name": "Gold A", "enabled": False}).json() == client.get(f"/api/pro/bots/{gid}").json()
    assert client.get(f"/api/pro/bots/{gid}").json()["enabled"] is False
    assert client.get("/api/pro/bots/nope/state").status_code == 404
    assert client.put("/api/pro/bots/nope/state/sim", json={}).status_code == 404
    assert client.delete(f"/api/pro/bots/{gid}").status_code == 200 and client.get("/api/pro/bots").json() == []


def test_the_result_of_the_test_is_served_and_agrees_with_its_own_rule(tmp_path):
    client = TestClient(create_app(tmp_path, start_scheduler=False, runner=Runner(lambda m: None)))
    d = client.get("/api/pro/test").json()
    five = d["timeframes"]["5m"]
    assert d["passes"] == (min(five["to_2025"]["avg_pct_of_notional"], five["2026"]["avg_pct_of_notional"]) > 0 and five["all"]["t"] > 2)
    assert five["to_2025"]["trades"] + five["2026"]["trades"] == five["all"]["trades"]


@pytest.mark.skipif(shutil.which("node") is None, reason="needs Node")
def test_the_replay_still_finds_the_code_of_the_page(tmp_path):
    """The lab cuts the rules out of index.html: a stop must cost 0.5% plus the fees and slippage, whatever the page looks like."""
    step = np.random.default_rng(3).normal(0, 0.0012, 14_000)
    close = 100 * np.exp(np.cumsum(step))
    opened = np.concatenate([[100], close[:-1]])
    t = 1_704_067_200_000 + 60_000 * np.arange(len(close))
    np.stack([t, opened, np.maximum(opened, close), np.minimum(opened, close), close, np.ones(len(close))], axis=1).astype(float).tofile(tmp_path / "X.f64")
    script = Path(__file__).resolve().parents[1] / "scripts" / "crypto_pro_replay.mjs"
    out = json.loads(subprocess.run(["node", str(script), str(tmp_path / "X.f64"), "5m", "costs"], check=True, capture_output=True, text=True).stdout)
    stops = [pnl / notional for _, _, _, why, pnl, notional in out if why == "SL"]
    assert len(out) > 30 and len(stops) > 5
    assert max(stops) < -0.0055 and np.median(stops) == pytest.approx(-0.006, abs=2e-4)


def test_each_bot_is_measured_against_holding_its_coin(tmp_path):
    import pandas as pd

    from app.pro.yardstick import next_to_holding
    from app.store import BarStore
    store, day = BarStore(tmp_path / "bars"), pd.Timestamp("2026-12-01")
    idx = pd.date_range(day, periods=5, name="date")
    store.save("crypto", "BTC", pd.DataFrame({k: [100.0, 110, 120, 130, 150] for k in ("open", "high", "low", "close")} | {"volume": 1.0}, index=idx))
    bot = {"preset": "default", "created_at": "2026-12-02T10:00:00+00:00"}
    at = idx[2].timestamp() * 1000
    pos = {"symbol": "BTCUSDT", "entryPrice": 120.0, "size": 2.0, "direction": 1, "margin": 240.0, "entryTime": at}
    state = {"sim": {"balance": 1000, "position": pos, "netDeposits": 0, "riskResetAt": 0}, "view": {"coin": "BTCUSDT"}}
    got = next_to_holding(bot, state, store, idx[-1].date())
    assert got["return_pct"] == pytest.approx(6) and got["hold_pct"] == pytest.approx((150 / 110 - 1) * 100) and got["hold_symbol"] == "BTCUSDT"
    state["sim"] |= {"riskResetAt": at, "netDeposits": 1000, "position": None}                 # a reset starts the comparison again
    got = next_to_holding(bot, state, store, idx[-1].date())
    assert got["return_pct"] == pytest.approx(-50) and got["hold_pct"] == pytest.approx(25)
    assert next_to_holding(bot, {}, store, idx[-1].date())["return_pct"] is None
    assert next_to_holding(bot, state | {"view": {"coin": "NEWUSDT"}}, store, idx[-1].date())["hold_pct"] is None
