import dataclasses
import json
import re
from datetime import date
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import db
from app.api import create_app
from app.models import RegimeResult, TradeOutcome
from app.scheduler import Runner
from app.store import BarStore
from tests.factories import make_bars
from tests.test_db import make_signal


@pytest.fixture
def setup(tmp_path):
    runner = Runner(lambda market: None)
    app = create_app(data_dir=tmp_path, start_scheduler=False, runner=runner)
    conn = db.connect(tmp_path / "trading.db")
    return TestClient(app), conn, runner, tmp_path


def seed(conn):
    run = db.start_run(conn, "stocks", date(2026, 12, 1))
    ids = [db.upsert_signal(conn, run, make_signal(s, d=date(2026, 12, 1))) for s in ("AAA", "BBB", "CCC")]
    db.save_regime(conn, RegimeResult("stocks", date(2026, 12, 1), 72, "Risk-on", 75.2, "yes", "high", {}))
    return ids


def test_health(setup):
    client, *_ = setup
    assert client.get("/api/health").json() == {"ok": True, "demo": False}


def test_signals_list_and_detail(setup):
    client, conn, _, tmp = setup
    ids = seed(conn)
    BarStore(tmp / "bars").save("stocks", "AAA", make_bars(list(range(1, 301)), start="2025-09-01"))
    lst = client.get("/api/signals").json()
    assert {s["symbol"] for s in lst} == {"AAA", "BBB", "CCC"}
    assert lst[0]["outcome"]["state"] == "pending"
    d = client.get(f"/api/signals/{ids[0]}").json()
    assert d["symbol"] == "AAA" and d["checks"] == {"tight_last": True}
    bars = client.get(f"/api/signals/{ids[0]}/bars?days=60").json()
    assert len(bars) == 60 and set(bars[0]) == {"time", "open", "high", "low", "close", "volume"}
    assert bars[0]["time"] < bars[-1]["time"]
    assert client.get("/api/signals?status=no_buy").json() == []


def test_headlines_come_with_the_signal_not_with_the_list(setup):
    client, conn, *_ = setup
    ids = seed(conn)
    conn.execute("UPDATE signals SET context_json=? WHERE id=?", ('{"news": [{"title": "AAA beats"}], "earnings_date": "2026-12-28"}', ids[0]))
    conn.commit()
    row = next(s for s in client.get("/api/signals").json() if s["symbol"] == "AAA")
    assert row["context"] == {"news": [], "earnings_date": "2026-12-28"}
    assert client.get(f"/api/signals/{ids[0]}").json()["context"]["news"] == [{"title": "AAA beats"}]


def test_signal_404(setup):
    client, *_ = setup
    assert client.get("/api/signals/12345").status_code == 404


def test_regime(setup):
    client, conn, *_ = setup
    seed(conn)
    r = client.get("/api/regime").json()
    assert r["stocks"]["zone"] == "Risk-on" and r["crypto"] is None


def test_stats_aggregates(setup):
    client, conn, *_ = setup
    a, b, c = seed(conn)
    for sid, st, r in ((a, "target", 1.98), (b, "target", 1.98), (c, "stop", -1.02)):
        db.update_outcome(conn, sid, TradeOutcome(st, date(2026, 12, 2), 100, date(2026, 12, 4), 101, r, 0, 0, 3))
    s = client.get("/api/stats").json()
    assert s["overall"]["n"] == 3
    assert s["overall"]["win_rate"] == pytest.approx(0.667, abs=1e-3)
    assert s["overall"]["expectancy"] == pytest.approx(0.98)
    assert s["by_setup"]["vcp"]["n"] == 3
    assert s["by_zone"]["Risk-on"]["n"] == 3
    assert s["equity"][-1]["cum_r"] == pytest.approx(2.94)


def test_post_run_409_when_running(setup):
    client, _, runner, _ = setup
    runner._locks["stocks"].acquire()
    try:
        assert client.post("/api/runs/stocks").status_code == 409
    finally:
        runner._locks["stocks"].release()
    assert client.post("/api/runs/forex").status_code == 422


def test_post_run_202(setup, monkeypatch):
    client, _, runner, _ = setup
    started = []
    monkeypatch.setattr(runner, "start", lambda m: started.append(m) or True)
    assert client.post("/api/runs/crypto").status_code == 202 and started == ["crypto"]


def test_runs_listing(setup):
    client, conn, *_ = setup
    seed(conn)
    r = client.get("/api/runs").json()
    assert r["runs"][0]["market"] == "stocks"
    assert r["running"] == {"stocks": False, "crypto": False}
    assert isinstance(r["sources"], list)


def test_settings_validation_rejects_risk_over_5(setup):
    client, *_ = setup
    assert client.put("/api/settings", json={"risk_pct": 6}).status_code == 422
    assert client.put("/api/settings", json={"capital": -1}).status_code == 422
    ok = client.put("/api/settings", json={"capital": 5000, "watchlist_crypto": [" sol ", "pepe"]})
    assert ok.status_code == 200
    s = client.get("/api/settings").json()
    assert s["capital"] == 5000 and s["watchlist_crypto"] == ["SOL", "PEPE"] and s["risk_pct"] == 1.0


def test_stats_zone_uses_latest_regime_on_or_before_signal(setup):
    client, conn, *_ = setup
    run = db.start_run(conn, "stocks", date(2026, 12, 1))
    sid = db.upsert_signal(conn, run, make_signal("ZZZ", d=date(2026, 12, 1)))
    db.save_regime(conn, RegimeResult("stocks", date(2026, 11, 27), 40, "Prudent", 24, "reduced", "high", {}))
    db.save_regime(conn, RegimeResult("stocks", date(2026, 12, 3), 80, "Risk-on", 88, "yes", "high", {}))
    db.update_outcome(conn, sid, TradeOutcome("stop", date(2026, 12, 2), 100, date(2026, 12, 3), 95, -1.02, 0, -1, 2))
    assert set(client.get("/api/stats").json()["by_zone"]) == {"Cautious"}


def test_stats_by_status_separates_confirmed_and_watch(setup):
    client, conn, *_ = setup
    run = db.start_run(conn, "stocks", date(2026, 12, 1))
    a = db.upsert_signal(conn, run, make_signal("AAA", "confirmed"))
    b = db.upsert_signal(conn, run, make_signal("BBB", "watch"))
    db.update_outcome(conn, a, TradeOutcome("target", date(2026, 12, 2), 100, date(2026, 12, 4), 110, 1.98, 2, 0, 3))
    db.update_outcome(conn, b, TradeOutcome("stop", date(2026, 12, 2), 100, date(2026, 12, 4), 95, -1.02, 0, -1, 3))
    s = client.get("/api/stats").json()
    assert s["by_status"]["confirmed"]["win_rate"] == 1.0
    assert s["by_status"]["watch"]["win_rate"] == 0.0


def test_legacy_romanian_zone_shown_in_english(setup):
    client, conn, *_ = setup
    run = db.start_run(conn, "stocks", date(2026, 12, 1))
    sid = db.upsert_signal(conn, run, make_signal("LEG", d=date(2026, 12, 1)))
    db.save_regime(conn, RegimeResult("stocks", date(2026, 12, 1), 40, "Prudent", 24, "reduced", "high", {}))
    db.update_outcome(conn, sid, TradeOutcome("stop", date(2026, 12, 2), 100, date(2026, 12, 3), 95, -1.02, 0, -1, 2))
    assert set(client.get("/api/stats").json()["by_zone"]) == {"Cautious"}
    assert client.get("/api/regime").json()["stocks"]["zone"] == "Cautious"


def test_api_messages_in_english(setup):
    client, _, runner, _ = setup
    assert client.get("/api/signals/999").json()["detail"] == "Signal not found"
    runner._locks["stocks"].acquire()
    try:
        assert client.post("/api/runs/stocks").json()["detail"] == "A run for this market is already in progress"
    finally:
        runner._locks["stocks"].release()
    assert client.put("/api/settings", json={"watchlist_stocks": ["B@D"]}).status_code == 422


def test_stats_by_veto_and_overall_excludes_vetoed(setup):
    client, conn, *_ = setup
    run = db.start_run(conn, "stocks", date(2026, 12, 1))
    a = db.upsert_signal(conn, run, make_signal("AAA", "confirmed"))
    v = make_signal("VVV", "no_buy")
    v.vetoed = True
    b = db.upsert_signal(conn, run, v)
    db.update_outcome(conn, a, TradeOutcome("target", date(2026, 12, 2), 100, date(2026, 12, 4), 110, 1.98, 2, 0, 3))
    db.update_outcome(conn, b, TradeOutcome("stop", date(2026, 12, 2), 100, date(2026, 12, 4), 95, -1.02, 0, -1, 3))
    s = client.get("/api/stats").json()
    assert s["overall"]["n"] == 1 and s["overall"]["win_rate"] == 1.0
    assert s["by_veto"]["vetoed"]["n"] == 1 and s["by_veto"]["vetoed"]["win_rate"] == 0.0
    assert s["by_veto"]["not_vetoed"]["n"] == 1
    assert "no_buy" not in s["by_status"]


def test_signal_detail_has_plan_now(setup):
    client, conn, *_ = setup
    run = db.start_run(conn, "stocks", date(2026, 12, 1))
    sid = db.upsert_signal(conn, run, make_signal("PN"))
    db.put_settings(conn, {"capital": 1000, "risk_pct": 2.0})
    d = client.get(f"/api/signals/{sid}").json()
    assert d["plan_now"]["qty"] == 2  # risk allows 3, but max position 25% of 1000 = 250 -> 2 at 100
    assert d["plan_now"]["effective_risk_pct"] == 2.0


def test_signal_detail_has_insights(setup):
    client, conn, *_ = setup
    run = db.start_run(conn, "stocks", date(2026, 12, 1))
    sid = db.upsert_signal(conn, run, make_signal("INS"))
    d = client.get(f"/api/signals/{sid}").json()
    assert "warnings" in d["insights"] and d["insights"]["winrate_ci_symbol"] is not None


def test_insiders_endpoint(setup, monkeypatch):
    client, conn, *_ = setup
    run = db.start_run(conn, "stocks", date(2026, 12, 1))
    sid = db.upsert_signal(conn, run, make_signal("INSD"))
    monkeypatch.setattr("app.api.fetch_insiders", lambda s: {"summary": {"buys_3m": 2}, "trades": []})
    assert client.get(f"/api/signals/{sid}/insiders").json()["summary"]["buys_3m"] == 2

    def boom(s):
        raise RuntimeError("down")

    monkeypatch.setattr("app.api.fetch_insiders", boom)
    r = client.get(f"/api/signals/{sid}/insiders")
    assert r.status_code == 503 and r.json()["detail"] == "Insider data unavailable"
    crun = db.start_run(conn, "crypto", date(2026, 12, 1))
    cid = db.upsert_signal(conn, crun, make_signal("SOL", market="crypto"))
    assert client.get(f"/api/signals/{cid}/insiders").status_code == 404


def test_events_api_crud_and_validation(setup):
    client, conn, *_ = setup
    r = client.post("/api/events", json={"market": "stocks", "symbol": "absi", "day": "2099-12-08",
                                         "kind": "clinical", "note": "ASH readout", "block": True})
    assert r.status_code == 200 and r.json()["symbol"] == "ABSI"
    eid = r.json()["id"]
    client.post("/api/events", json={"market": "stocks", "symbol": "OLD", "day": "2020-01-01", "kind": "other",
                                     "note": "past", "block": False})
    assert [e["symbol"] for e in client.get("/api/events?upcoming=1").json()] == ["ABSI"]
    assert len(client.get("/api/events").json()) == 2
    assert [e["id"] for e in client.get("/api/events?symbol=ABSI&market=stocks").json()] == [eid]
    for bad in ({"kind": "earnings"}, {"note": "x" * 201}, {"symbol": "BAD SYMBOL!"}, {"market": "forex"}):
        body = {"market": "stocks", "symbol": "ABSI", "day": "2099-12-08", "kind": "clinical", "note": "n", **bad}
        assert client.post("/api/events", json=body).status_code == 422
    assert client.delete(f"/api/events/{eid}").status_code == 200
    assert client.delete(f"/api/events/{eid}").status_code == 404


def test_event_added_after_signal_does_not_change_status(setup):
    client, conn, *_ = setup
    run = db.start_run(conn, "stocks", date(2026, 12, 1))
    sid = db.upsert_signal(conn, run, make_signal("EVT"))
    before = client.get(f"/api/signals/{sid}").json()
    client.post("/api/events", json={"market": "stocks", "symbol": "EVT", "day": "2026-12-02", "kind": "clinical",
                                     "note": "readout", "block": True})
    after = client.get(f"/api/signals/{sid}").json()
    assert after["status"] == before["status"] and after["vetoed"] == before["vetoed"]
    md = client.get(f"/api/signals/{sid}/export.md").text
    assert "readout" in md



def test_events_upcoming_uses_new_york_date(setup, monkeypatch):
    from datetime import UTC, datetime

    import app.api as api_mod

    assert api_mod.today_ny(datetime(2026, 12, 2, 2, 0, tzinfo=UTC)) == date(2026, 12, 1)  # 21:00 NY on Dec 1
    client, conn, *_ = setup
    db.add_event(conn, "stocks", "AAA", date(2026, 12, 1), "other", "today in NY", True)
    db.add_event(conn, "stocks", "AAA", date(2026, 11, 30), "other", "yesterday", True)
    monkeypatch.setattr(api_mod, "today_ny", lambda now=None: date(2026, 12, 1))
    assert [e["note"] for e in client.get("/api/events?upcoming=1").json()] == ["today in NY"]


def test_events_list_strips_symbol_and_validates_market(setup):
    client, conn, *_ = setup
    db.add_event(conn, "stocks", "AAA", date(2099, 1, 1), "other", "x", True)
    assert len(client.get("/api/events?symbol=%20aaa%20").json()) == 1
    assert client.get("/api/events?market=forex").status_code == 422


def _closed(conn, n, r=1.0, prefix="P"):
    from app.models import TradeOutcome

    run = db.start_run(conn, "stocks", date(2026, 12, 1))
    for i in range(n):
        sid = db.upsert_signal(conn, run, make_signal(f"{prefix}{i}", d=date(2026, 11, 1 + i)))
        db.update_outcome(conn, sid, TradeOutcome("target" if i % 2 else "stop", date(2026, 11, 2 + i), 100,
                                                  date(2026, 11, 5 + i), 101, r if i % 2 else -1.0, 0, 0, 3))


def test_performance_endpoint_and_report(setup):
    client, conn, *_ = setup
    _closed(conn, 3)
    assert client.get("/api/stats/performance").json() == {"enough": False, "n": 3}
    r = client.get("/api/stats/report.html")
    assert r.status_code == 404 and r.json()["detail"] == "Not enough closed signals"
    _closed(conn, 6, r=2.0, prefix="Q")
    p = client.get("/api/stats/performance?market=stocks").json()
    assert p["enough"] and p["n"] == 9
    r = client.get("/api/stats/report.html")
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/html")
    assert "attachment" in r.headers["content-disposition"]


def test_validation_endpoint(setup):
    from app.models import OddsResult, TradeOutcome

    client, conn, *_ = setup
    assert client.get("/api/stats/validation?market=stocks").json()["setups"] == {}
    db.save_validation(conn, "stocks", "vcp", {"periods": {"cutoff": "2023-12-01", "older": {"n": 5}, "recent": {"n": 3}},
                                               "calibration": [{"bucket": "40–50", "n": 8}], "n_trades": 8,
                                               "n_predicted": 8})
    run = db.start_run(conn, "stocks", date(2026, 12, 1))
    for i, (r, wr) in enumerate(((2.0, 0.78), (-1.0, 0.78))):
        sig = make_signal(f"L{i}", d=date(2026, 11, 2 + i))
        sig.odds_symbol = OddsResult(12, wr, 1.5, 0.4, False)
        sid = db.upsert_signal(conn, run, sig)
        db.update_outcome(conn, sid, TradeOutcome("target" if r > 0 else "stop", date(2026, 11, 3 + i), 100,
                                                  date(2026, 11, 6 + i), 101, r, 0, 0, 3))
    v = client.get("/api/stats/validation?market=stocks").json()
    assert v["setups"]["vcp"]["periods"]["older"]["n"] == 5 and v["setups"]["vcp"]["live"]["n"] == 2
    assert v["live_calibration"] == [{"bucket": "≥70", "n": 2, "predicted": 0.78, "actual": 0.5,
                                      "ci": v["live_calibration"][0]["ci"]}]


def test_stats_trades_lists_every_tracked_signal(setup):
    from app.models import TradeOutcome

    client, conn, *_ = setup
    run = db.start_run(conn, "stocks", date(2026, 12, 1))
    win = db.upsert_signal(conn, run, make_signal("WIN", d=date(2026, 11, 2)))
    loss = db.upsert_signal(conn, run, make_signal("LOSS", d=date(2026, 11, 3)))
    db.upsert_signal(conn, run, make_signal("WAIT", d=date(2026, 11, 4)))
    vetoed = make_signal("VETO", status="no_buy", d=date(2026, 11, 5))
    vetoed.vetoed = True
    db.upsert_signal(conn, run, vetoed)
    db.upsert_signal(conn, run, make_signal("NOPE", status="no_buy", d=date(2026, 11, 6)))
    db.update_outcome(conn, win, TradeOutcome("target", date(2026, 11, 3), 100, date(2026, 11, 9), 110.2, 1.98, 2.1, -0.2, 4))
    db.update_outcome(conn, loss, TradeOutcome("stop", date(2026, 11, 4), 100, date(2026, 11, 6), 94.9, -1.02, 0.3, -1, 2))
    rows = client.get("/api/stats/trades").json()
    assert [r["symbol"] for r in rows] == ["WAIT", "LOSS", "WIN"]  # newest first; vetoed and untracked excluded
    by = {r["symbol"]: r for r in rows}
    assert by["WIN"]["state"] == "target" and by["WIN"]["r"] == 1.98 and by["WIN"]["exit_price"] == 110.2
    assert by["LOSS"]["state"] == "stop" and by["WAIT"]["state"] == "pending"
    assert {"entry", "stop", "target_2r", "entry_date", "exit_date", "bars_held", "action", "status", "direction",
            "exit_mode"} <= set(by["WIN"])
    assert client.get("/api/stats/trades?market=crypto").json() == []
    assert len(client.get("/api/stats/trades?setup=vcp").json()) == 3



def test_trailing_exits_count_in_stats(setup):
    from app.models import TradeOutcome

    client, conn, *_ = setup
    run = db.start_run(conn, "stocks", date(2026, 12, 1))
    sid = db.upsert_signal(conn, run, make_signal("TRL", d=date(2026, 11, 2)))
    db.update_outcome(conn, sid, TradeOutcome("trail", date(2026, 11, 3), 100, date(2026, 11, 20), 106, 1.4, 2.2, -0.3, 13))
    st = client.get("/api/stats").json()
    assert st["overall"]["n"] == 1 and st["overall"]["win_rate"] == 1.0


def test_live_calibration_uses_stored_odds_used(setup):
    from app.models import OddsResult, TradeOutcome

    client, conn, *_ = setup
    run = db.start_run(conn, "stocks", date(2026, 12, 1))
    s = make_signal("USED", d=date(2026, 11, 2))
    s.odds_symbol = OddsResult(12, 0.78, 1.5, 0.4, False)
    s.odds_used = OddsResult(1626, 0.47, 1.6, 0.2, False, bucket="all")
    sid = db.upsert_signal(conn, run, s)
    db.update_outcome(conn, sid, TradeOutcome("stop", date(2026, 11, 3), 100, date(2026, 11, 6), 95, -1.0, 0, -1, 3))
    cal = client.get("/api/stats/validation?market=stocks").json()["live_calibration"]
    assert cal[0]["bucket"] == "40–50" and cal[0]["predicted"] == 0.47


def test_news_endpoint(setup, monkeypatch):
    client, *_ = setup
    monkeypatch.setattr("app.api.check_news", lambda symbol, market, hours: {"symbol": symbol, "market": market,
                                                                             "hours": hours, "items": [], "sources": []})
    assert client.get("/api/news/stocks/absi?hours=48").json()["symbol"] == "ABSI"
    assert client.get("/api/news/stocks/ABSI?hours=12").status_code == 422
    assert client.get("/api/news/forex/ABSI?hours=24").status_code == 422


def test_signal_detail_has_score_max_for_its_market(setup):
    client, conn, *_ = setup
    run = db.start_run(conn, "stocks", date(2026, 12, 1))
    sid = db.upsert_signal(conn, run, make_signal("SM"))
    d = client.get(f"/api/signals/{sid}").json()
    assert d["score_max"] == {"setup": 30, "relative_strength": 20, "history": 25, "liquidity": 10, "regime": 15,
                              "sentiment": 10}


def test_score_max_uses_the_weights_stored_with_the_signal(setup):
    client, conn, *_ = setup
    run = db.start_run(conn, "stocks", date(2026, 12, 1))
    sig = make_signal("SW")
    sig.context = {"score_weights": {"setup": 40, "relative_strength": 10, "history": 20, "liquidity": 10, "regime": 20}}
    sid = db.upsert_signal(conn, run, sig)
    d = client.get(f"/api/signals/{sid}").json()
    assert d["score_max"]["setup"] == 40 and d["score_max"]["sentiment"] == 10


def test_older_signal_page_respects_budget_given_to_todays_buys(setup):
    client, conn, *_ = setup
    old_run = db.start_run(conn, "stocks", date(2026, 11, 30))
    old = db.upsert_signal(conn, old_run, make_signal("OLD", d=date(2026, 11, 30)))
    run = db.start_run(conn, "stocks", date(2026, 12, 1))
    db.upsert_signal(conn, run, make_signal("NEW", d=date(2026, 12, 1)))
    for i in range(7):                                        # 7 of 8 positions open; today's BUY takes the last slot
        fid = db.upsert_signal(conn, old_run, make_signal(f"P{i}", d=date(2026, 11, 30)))
        db.add_position(conn, db.get_signal(conn, fid), 100.0, 1, date(2026, 11, 30), f"S{i}")
    d = client.get(f"/api/signals/{old}").json()
    assert d["action_now"]["action"] == "wait" and d["action_now"]["reasons"] == ["8 of 8 positions open"]


def _save(store, market, sym, close, freq="B"):
    import pandas as pd

    idx = pd.date_range("2025-01-01", periods=len(close), freq=freq, name="date")
    store.save(market, sym, pd.DataFrame({"open": close, "high": close, "low": close, "close": close, "volume": 1e7},
                                         index=idx))


def test_portfolios_endpoint_gives_each_strategy_its_holdings_in_money(setup, monkeypatch):
    import numpy as np

    client, conn, _runner, tmp = setup
    store = BarStore(tmp / "bars")
    n = 320
    _save(store, "stocks", "SPY", np.linspace(400, 600, n))                 # market above its average: invested
    for k, sym in enumerate(["AAA", "BBB", "CCC"]):
        _save(store, "stocks", sym, np.linspace(50, 50 + 40 * (k + 1), n))  # CCC rose most
    for sym in ("TLT", "GLD"):
        _save(store, "stocks", sym, np.linspace(100, 80, n))                # falling: not held
    for sym, top in (("BTC", 90000.0), ("ETH", 3000.0)):
        _save(store, "crypto", sym, np.linspace(top / 2, top, n), freq="D")
    db.put_settings(conn, {"capital": 100000})
    client.put("/api/admin/settings", json={"strategies.momentum_portfolio.stocks.holdings": 2,
                                            "strategies.momentum_portfolio.markets.stocks": True})
    assert client.get("/api/portfolios").json()["core"]["available"] is False                  # EFA, DBC, ... not downloaded yet
    monkeypatch.setattr("app.engine.portfolio_track.missing_prices", lambda *a: [])      # these worlds have only a few symbols
    d = client.get("/api/portfolios").json()
    ms = d["momentum"]["stocks"]
    assert ms["budget"] == 25000 and [h["symbol"] for h in ms["holdings"]] == ["CCC", "BBB"]
    assert ms["holdings"][0]["amount"] == 12500 and "TLT" not in [h["symbol"] for h in ms["holdings"]]
    assert d["momentum"]["stocks_research"]["supported"] is False and d["momentum"]["crypto_research"]["supported"] is False
    tr = d["core"]
    held = {a["symbol"]: a for a in tr["assets"]}
    assert tr["budget"] == 30000 and held["SPY"]["held"] and not held["TLT"]["held"] and held["BTC"]["held"]
    assert held["SPY"]["amount"] > held["BTC"]["amount"] > 0 and tr["invested"] <= 30000
    assert d["core"]["research"]["max_dd"] > d["core"]["research"]["bh_max_dd"]
    fast = {a["symbol"]: a for a in d["crypto_trend"]["assets"]}
    assert d["crypto_trend"]["budget"] == 10000 and fast["BTC"]["held"] and fast["ETH"]["held"]   # both rising
    assert fast["BTC"]["amount"] == 5000 and d["crypto_trend"]["research"]["supported"] is True
    mc = d["momentum"]["crypto"]
    assert mc["vol_target"] == 0.6 and 0 < mc["exposure"] <= 1                       # the brake is on for crypto
    assert d["momentum"]["stocks"]["vol_target"] is None and d["momentum"]["stocks"]["exposure"] == 1.0
    assert d["momentum"]["crypto_brake_research"]["supported"] is True


def test_portfolios_endpoint_without_data_or_switched_off(setup):
    client, *_ = setup
    d = client.get("/api/portfolios").json()
    assert d["momentum"]["stocks"]["available"] is False and d["core"]["available"] is False
    client.put("/api/admin/settings", json={"strategies.core_book.enabled": False, "strategies.crypto_trend.enabled": False})
    d = client.get("/api/portfolios").json()
    assert d["core"]["enabled"] is False and d["crypto_trend"]["enabled"] is False


def test_scheduler_can_be_switched_off_for_tests(tmp_path, monkeypatch):
    monkeypatch.setenv("TV2_SCHEDULER", "0")
    started = []
    monkeypatch.setattr("app.api.setup_scheduler", lambda *a, **k: started.append(1))
    with TestClient(create_app(data_dir=tmp_path, runner=Runner(lambda m: None))) as client:
        assert client.get("/api/health").status_code == 200
    assert started == []


def test_strategy_performance_puts_every_strategy_side_by_side(setup):
    client, conn, _runner, tmp = setup
    run = db.start_run(conn, "stocks", date(2026, 12, 1))
    import dataclasses

    def as_high52(sig):
        return dataclasses.replace(sig, candidate=dataclasses.replace(sig.candidate, setup="high52"))
    a = db.upsert_signal(conn, run, as_high52(make_signal("AAA", "confirmed")))
    b = db.upsert_signal(conn, run, as_high52(make_signal("BBB", "confirmed")))
    old = db.upsert_signal(conn, run, make_signal("CCC", "confirmed"))           # a removed setup (vcp): not listed
    db.update_outcome(conn, a, TradeOutcome("target", date(2026, 12, 2), 100, date(2026, 12, 4), 110, 2.0, 2, 0, 3))
    db.update_outcome(conn, b, TradeOutcome("stop", date(2026, 12, 2), 100, date(2026, 12, 5), 95, -1.0, 0, -1, 3))
    db.update_outcome(conn, old, TradeOutcome("stop", date(2026, 12, 2), 100, date(2026, 12, 5), 95, -1.0, 0, -1, 3))
    d = {s["id"]: s for s in client.get("/api/strategies/performance").json()["strategies"]}
    assert list(d) == ["pullback", "high52", "momentum_burst", "momentum_portfolio:stocks", "momentum_portfolio:crypto",
                       "core_book", "crypto_trend"]
    h = d["high52"]
    assert h["kind"] == "signals" and h["live"]["n"] == 2 and h["live"]["total_r"] == pytest.approx(1.0)
    assert h["live"]["max_drawdown_r"] == pytest.approx(-1.0) and h["verdict"] == "too_early"   # 2 of 20 trades
    assert [p["cum_r"] for p in h["live"]["points"]] == [2.0, 1.0]
    assert d["pullback"]["live"]["n"] == 0 and d["pullback"]["verdict"] == "not_started"
    assert d["core_book"]["kind"] == "portfolio" and d["core_book"]["verdict"] == "not_started"


def test_signal_page_sizes_with_the_strategys_own_risk_like_the_buy_action(setup):
    client, conn, *_ = setup
    run = db.start_run(conn, "stocks", date(2026, 12, 1))
    sig = make_signal("STR")
    sig.candidate = dataclasses.replace(sig.candidate, setup="pullback")
    sid = db.upsert_signal(conn, run, sig)
    db.put_settings(conn, {"capital": 100000, "risk_pct": 2.0})          # the old account-wide risk is not used
    d = client.get(f"/api/signals/{sid}").json()
    assert d["plan_now"]["risk_pct"] == 0.25                              # Trend pullback's own risk per trade
    assert d["plan_now"]["qty"] == d["action_now"]["qty"] or d["action_now"]["action"] != "buy"


def test_the_count_of_tested_versions_is_the_same_everywhere():
    root = Path(__file__).resolve().parents[2]
    lab = re.search(r"^TRIALS = (\d+)", (root / "backend/scripts/account_lab.py").read_text(), re.M)[1]
    page = re.search(r"TRIED = (\d+)", (root / "frontend/src/lib/methods.ts").read_text())[1]
    readme = re.search(r"Every method tested, (\d+) versions", (root / "README.md").read_text())[1]
    report = json.loads((root / "backend/app/research/account_test.json").read_text())["trials"]
    assert lab == page == readme == str(report)


def test_the_whole_account_test_result_is_served_for_the_stats_page(setup):
    client, *_ = setup
    d = client.get("/api/account/test").json()
    assert d["point_in_time"] is True and d["beats_spy"] is True
    assert d["taken"] == 0 and d["signals"]["profit_factor"] is None and d["orders"]["n"] == 1      # no signal has money
    assert d["robustness"]["runs"] == 9 and d["robustness"]["robust"] is True   # G9
    assert d["above_bills"]["account"]["recent"] > d["above_bills"]["spy"]["recent"]
    assert d["edge"]["rolling"]["windows"] > 60 and d["edge"]["bootstrap"]["runs"] == 2000   # G11
    assert [c["multiple"] for c in d["cost_stress"]] == [2, 3] and [c["beats_spy"] for c in d["cost_stress"]] == [True, True]   # G12
    assert d["start"] == "2017-12-29"
    assert {"Whole account (as configured)", "SPY buy & hold"} <= set(d["rows"])
    assert d["rows"]["SPY buy & hold"]["all"]["cagr"] > 0 and len(d["curve"]) > 50


def test_a_strategy_losing_clearly_in_live_trading_is_paused_by_the_health_check(setup):
    client, conn, *_ = setup
    run = db.start_run(conn, "stocks", date(2026, 11, 2))
    for i in range(40):                                             # 40 closed live trades at −0.6R … −0.4R
        s = make_signal(f"L{i}", d=date(2026, 11, 2))
        s.candidate = dataclasses.replace(s.candidate, setup="pullback")
        sid = db.upsert_signal(conn, run, s)
        conn.execute("UPDATE outcomes SET state='stop', r=?, exit_date='2026-11-20' WHERE signal_id=?", (-0.4 - (i % 3) * 0.1, sid))
    conn.commit()
    run2 = db.start_run(conn, "stocks", date(2026, 12, 1))
    new = make_signal("NEWP")
    new.candidate = dataclasses.replace(new.candidate, setup="pullback")
    nid = db.upsert_signal(conn, run2, new)
    d = client.get(f"/api/signals/{nid}").json()
    assert d["action_now"]["action"] == "wait"
    assert d["action_now"]["reasons"][0].startswith("Paused by the health check: live −0.50R per trade over 40 trades")
    perf = {s["id"]: s for s in client.get("/api/strategies/performance").json()["strategies"]}
    assert perf["pullback"]["health"]["stocks"]["status"] == "paused" and perf["high52"]["health"]["stocks"]["status"] == "too_early"
    client.put("/api/admin/settings", json={"strategies.pullback.health.pause": False})   # the switch lifts it
    assert client.get(f"/api/signals/{nid}").json()["action_now"]["action"] != "wait" or \
        "health check" not in client.get(f"/api/signals/{nid}").json()["action_now"]["reasons"][0]


def test_page_files_are_cached_and_a_missing_one_is_not_the_home_page(tmp_path):
    dist = tmp_path / "dist"
    (dist / "assets").mkdir(parents=True)
    (dist / "index.html").write_text("<html>home</html>")
    (dist / "assets" / "Stats-abc.js").write_text("export {}")
    client = TestClient(create_app(data_dir=tmp_path / "data", static_dir=dist, start_scheduler=False))
    assert client.get("/stats").headers["cache-control"] == "no-cache"
    assert "immutable" in client.get("/assets/Stats-abc.js").headers["cache-control"]
    assert client.get("/assets/Stats-old.js").status_code == 404


def test_a_run_cut_off_by_a_restart_is_closed(tmp_path):
    from datetime import date

    conn = db.connect(tmp_path / "trading.db")
    db.start_run(conn, "stocks", date(2026, 12, 24))
    conn.close()
    c = TestClient(create_app(tmp_path, start_scheduler=False))
    r = c.get("/api/runs").json()["runs"][0]
    assert r["status"] == "failed" and "restarted" in r["summary"]["error"]
