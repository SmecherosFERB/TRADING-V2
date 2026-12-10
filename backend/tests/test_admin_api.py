import logging
from datetime import date

import pytest
from fastapi.testclient import TestClient

from app import db
from app.api import create_app
from app.config import get_param
from app.logs import run_context
from app.models import OddsResult
from app.scheduler import Runner


@pytest.fixture
def setup(tmp_path):
    runner = Runner(lambda market: None)
    app = create_app(data_dir=tmp_path, start_scheduler=False, runner=runner)
    yield TestClient(app), db.connect(tmp_path / "trading.db"), runner
    from app.logs import DbLogHandler

    root = logging.getLogger()
    for h in list(root.handlers):
        if isinstance(h, DbLogHandler):
            root.removeHandler(h)


def test_logs_endpoint_filters_and_export(setup):
    client, *_ = setup
    with run_context("stocks", 3):
        logging.getLogger("app.pipeline").warning("bars failed for XYZ: timeout")
    logging.getLogger("app.pipeline").info("hello")
    rows = client.get("/api/admin/logs?level=WARNING").json()
    assert [r["message"] for r in rows] == ["bars failed for XYZ: timeout"]
    assert client.get("/api/admin/logs?run_id=3").json()[0]["market"] == "stocks"
    exp = client.get("/api/admin/logs/export?q=xyz")
    assert exp.headers["content-type"].startswith("text/plain")
    assert "WARNING" in exp.text and "XYZ" in exp.text and "[stocks#3]" in exp.text


def test_settings_get_put_reset(setup):
    client, conn, _ = setup
    fields = client.get("/api/admin/settings").json()
    assert any(f["key"] == "odds.max_bars" and f["value"] == 20 for f in fields)
    r = client.put("/api/admin/settings", json={"odds.max_bars": 30})
    assert r.status_code == 200 and get_param("odds.max_bars") == 30
    assert db.get_overrides(conn) == {"odds.max_bars": 30}
    assert client.delete("/api/admin/settings/odds.max_bars").status_code == 200
    assert get_param("odds.max_bars") == 20
    client.put("/api/admin/settings", json={"odds.target_r": 3})
    client.delete("/api/admin/settings")
    assert get_param("odds.target_r") == 2.0


def test_settings_put_422_has_field_errors(setup):
    client, conn, _ = setup
    r = client.put("/api/admin/settings", json={"odds.max_bars": 999, "costs.stocks": 0.002})
    assert r.status_code == 422
    assert "odds.max_bars" in r.json()["detail"]["errors"]
    assert db.get_overrides(conn) == {}


def test_stats_keys_mark_setup_stats_stale(setup):
    client, conn, _ = setup
    db.save_setup_stats(conn, "stocks", "vcp", {"all": OddsResult(40, 0.5, 1.9, 0.3, False)})
    client.put("/api/admin/settings", json={"universe.crypto_top_n": 50})
    assert db.setup_stats_updated(conn, "stocks") is not None
    client.put("/api/admin/settings", json={"costs.stocks": 0.002})
    assert db.setup_stats_updated(conn, "stocks").year == 1970
    assert db.get_setup_stats(conn, "stocks", "vcp", "all") is not None


def test_overrides_loaded_at_startup(tmp_path):
    conn = db.connect(tmp_path / "trading.db")
    db.put_overrides(conn, {"odds.max_bars": 45})
    create_app(data_dir=tmp_path, start_scheduler=False, runner=Runner(lambda m: None))
    assert get_param("odds.max_bars") == 45


def test_system_info(setup):
    client, *_ = setup
    s = client.get("/api/admin/system").json()
    assert s["version"] == "dev"
    assert set(s["cached_symbols"]) == {"stocks", "crypto"}
    assert s["db_bytes"] > 0 and "next_runs" in s


def test_recompute_409_when_running(setup):
    client, conn, runner = setup
    db.save_setup_stats(conn, "stocks", "vcp", {"all": OddsResult(40, 0.5, 1.9, 0.3, False)})
    db.save_setup_stats(conn, "crypto", "vcp", {"all": OddsResult(40, 0.5, 1.9, 0.3, False)})
    runner._locks["crypto"].acquire()
    try:
        assert client.post("/api/admin/setup-stats/recompute?market=crypto").status_code == 409
        assert db.setup_stats_updated(conn, "crypto").year != 1970  # nothing marked when refused
    finally:
        runner._locks["crypto"].release()
    assert db.setup_stats_updated(conn, "stocks").year != 1970
    assert client.post("/api/admin/setup-stats/recompute?market=forex").status_code == 422


def test_system_reports_counts(setup):
    client, conn, _ = setup
    db.save_setup_stats(conn, "stocks", "vcp", {"all": OddsResult(40, 0.5, 1.9, 0.3, False),
                                                "bull": OddsResult(30, 0.5, 1.9, 0.3, False)})
    s = client.get("/api/admin/system").json()
    assert s["setup_stats_counts"]["stocks"]["vcp"] == {"all": 40, "bull": 30}



def test_pullback_rule_marks_stats_stale(setup):
    client, conn, _ = setup
    db.save_setup_stats(conn, "stocks", "pullback", {"all": OddsResult(40, 0.5, 1.9, 0.3, False)})
    r = client.put("/api/admin/settings", json={"setups.pullback.max_depth_pct": 0.2,
                                                "setups.pullback.max_depth_atr": 2.5,
                                                "setups.pullback.require_close_above_sma20": True})
    assert r.status_code == 200
    assert db.setup_stats_updated(conn, "stocks").year == 1970


def test_data_quality_endpoint(setup):
    client, conn, _ = setup
    assert client.get("/api/admin/data-quality?market=stocks").json() == {"run_id": None, "issues": []}
    run = db.start_run(conn, "stocks", date(2026, 12, 1))
    db.save_data_issues(conn, run, "stocks", [{"symbol": "AAA", "check": "big_move", "severity": "warning",
                                               "detail": "+85% on 2026-11-20", "first_date": "2026-11-20"}])
    db.finish_run(conn, run, "ok", {})
    r = client.get("/api/admin/data-quality?market=stocks").json()
    assert r["run_id"] == run and r["issues"][0]["symbol"] == "AAA"



def test_data_quality_shows_latest_clean_run(setup):
    client, conn, _ = setup
    r1 = db.start_run(conn, "stocks", date(2026, 12, 1))
    db.save_data_issues(conn, r1, "stocks", [{"symbol": "XYZ", "check": "positive_prices", "severity": "error",
                                              "detail": "zero price", "first_date": "2026-11-30"}])
    db.finish_run(conn, r1, "ok", {})
    r2 = db.start_run(conn, "stocks", date(2026, 12, 2))
    db.finish_run(conn, r2, "ok", {})
    assert client.get("/api/admin/data-quality?market=stocks").json() == {"run_id": r2, "issues": []}


def test_exit_mode_choice_setting(setup):
    client, conn, _ = setup
    k = "strategies.pullback.plan.exit_mode"
    f = next(x for x in client.get("/api/admin/settings").json() if x["key"] == k)
    assert f["type"] == "choice" and f["choices"] == ["fixed", "partial_trail", "trail_ema20", "chandelier"]
    assert f["strategy"] == "pullback" and f["section"] == "Exits"
    assert client.put("/api/admin/settings", json={k: "wild"}).status_code == 422
    r = client.put("/api/admin/settings", json={k: "chandelier"})
    assert r.status_code == 200 and next(x for x in r.json() if x["key"] == k)["value"] == "chandelier"


def test_reddit_secret_never_sent_back(setup):
    client, conn, _ = setup
    assert client.put("/api/admin/settings", json={"reddit.client_secret": "s3cr3t"}).status_code == 200
    f = next(x for x in client.get("/api/admin/settings").json() if x["key"] == "reddit.client_secret")
    assert f["value"] != "s3cr3t" and f["secret"] is True and f["overridden"] is True
    assert "s3cr3t" not in client.get("/api/admin/settings").text
    client.put("/api/admin/settings", json={"reddit.client_secret": ""})  # empty = keep the stored secret
    assert db.get_overrides(conn)["reddit.client_secret"] == "s3cr3t"


def test_crypto_exit_rule_setting_saves_and_marks_stats_stale(setup, monkeypatch):
    client, conn, _ = setup
    marked = []
    monkeypatch.setattr("app.admin_api.db.mark_setup_stats_stale", lambda c: marked.append(1))
    from app.config import strategy_scope

    r = client.put("/api/admin/settings", json={"strategies.high52.crypto.plan.exit_mode": "chandelier"})
    with strategy_scope("high52"):
        assert r.status_code == 200 and get_param("plan.exit_mode", "crypto") == "chandelier"
        assert get_param("plan.exit_mode", "stocks") == "partial_trail" and marked
    with strategy_scope("momentum_burst"):
        assert get_param("plan.exit_mode", "crypto") == "trail_ema20"   # another strategy: untouched


def test_only_settings_that_change_simulated_trades_mark_stats_stale(setup, monkeypatch):
    client, conn, _ = setup
    marked = []
    monkeypatch.setattr("app.admin_api.db.mark_setup_stats_stale", lambda c: marked.append(1))
    r = client.put("/api/admin/settings", json={"plan.reduced_risk_mult": 0.3, "odds.require_positive_bucket": True})
    assert r.status_code == 200 and marked == []
    client.put("/api/admin/settings", json={"odds.max_bars": 25})
    assert marked == [1]


def test_reset_all_general_settings_keeps_the_strategies_own(setup):
    client, conn, _ = setup
    client.put("/api/admin/settings", json={"odds.max_bars": 30, "strategies.high52.risk.max_positions": 2})
    client.delete("/api/admin/settings?keep_strategies=true")
    ov = db.get_overrides(conn)
    assert "odds.max_bars" not in ov and ov["strategies.high52.risk.max_positions"] == 2
