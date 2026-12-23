from datetime import date

from app import db
from app.models import Candidate, OddsResult, RegimeResult, Signal, TradeOutcome, TradePlan


def make_signal(symbol="AAA", status="confirmed", d=date(2026, 12, 1), market="stocks", entry_type="buy_stop"):
    c = Candidate(symbol, market, "vcp", d, entry_type, 100.0, 95.0, 2.0, 0.8, {"tight_last": True}, 5e7)
    plan = TradePlan(100.0, 94.9, 110.2, 115.3, 19, 96.9, 1900.0)
    odds = OddsResult(12, 0.6, 1.8, 0.5, False, 1, [{"signal_date": date(2025, 1, 2), "state": "target", "r": 1.98}])
    return Signal(c, plan, odds, None, 75.0, {"setup": 24.0}, status, ["ok"])


def test_signal_roundtrip_and_unique(tmp_path):
    conn = db.connect(tmp_path / "t.db")
    run = db.start_run(conn, "stocks", date(2026, 12, 1))
    sid = db.upsert_signal(conn, run, make_signal())
    sid2 = db.upsert_signal(conn, run, make_signal())
    assert sid == sid2
    rows = db.list_signals(conn)
    assert len(rows) == 1
    s = db.get_signal(conn, sid)
    assert s["symbol"] == "AAA" and s["checks"] == {"tight_last": True}
    assert s["odds_symbol"]["cases"][0]["signal_date"] == "2025-01-02"
    assert s["outcome"]["state"] == "pending"
    assert db.get_signal(conn, 999) is None


def test_no_buy_is_not_tracked(tmp_path):
    conn = db.connect(tmp_path / "t.db")
    run = db.start_run(conn, "stocks", date(2026, 12, 1))
    sid = db.upsert_signal(conn, run, make_signal(status="no_buy"))
    assert db.get_signal(conn, sid)["outcome"] is None
    assert db.open_outcomes(conn) == []


def test_list_signals_filters(tmp_path):
    conn = db.connect(tmp_path / "t.db")
    run = db.start_run(conn, "stocks", date(2026, 12, 1))
    db.upsert_signal(conn, run, make_signal("AAA", "confirmed"))
    db.upsert_signal(conn, run, make_signal("BBB", "watch"))
    db.upsert_signal(conn, run, make_signal("CCC", "watch", d=date(2026, 11, 30)))
    assert {r["symbol"] for r in db.list_signals(conn, status="watch")} == {"BBB", "CCC"}
    assert {r["symbol"] for r in db.list_signals(conn, signal_date=date(2026, 12, 1))} == {"AAA", "BBB"}


def test_runs_and_regime(tmp_path):
    conn = db.connect(tmp_path / "t.db")
    rid = db.start_run(conn, "crypto", date(2026, 11, 30))
    assert db.last_ok_run(conn, "crypto") is None
    db.finish_run(conn, rid, "ok", {"universe": 3})
    last = db.last_ok_run(conn, "crypto")
    assert last["session_date"] == date(2026, 11, 30) and last["summary"]["universe"] == 3
    r = RegimeResult("crypto", date(2026, 11, 30), 55.0, "Neutru", 48.0, "yes", "high", {"x": {"score": 1}})
    db.save_regime(conn, r)
    assert db.latest_regime(conn, "crypto")["zone"] == "Neutru"


def test_settings_defaults_and_patch(tmp_path):
    conn = db.connect(tmp_path / "t.db")
    s = db.get_settings(conn)
    assert s["capital"] == 10000 and s["risk_pct"] == 1.0 and s["watchlist_stocks"] == []
    db.put_settings(conn, {"capital": 5000})
    assert db.get_settings(conn)["capital"] == 5000
    assert db.get_settings(conn)["risk_pct"] == 1.0


def test_outcome_update_and_dominance_and_setup_stats(tmp_path):
    conn = db.connect(tmp_path / "t.db")
    run = db.start_run(conn, "stocks", date(2026, 12, 1))
    sid = db.upsert_signal(conn, run, make_signal())
    db.update_outcome(conn, sid, TradeOutcome("target", date(2026, 12, 2), 100.0, date(2026, 12, 5), 110.2, 1.98, 2.1, -0.3, 4))
    assert db.get_signal(conn, sid)["outcome"]["r"] == 1.98
    assert db.open_outcomes(conn) == []
    db.add_dominance(conn, date(2026, 11, 30), 57.1)
    db.add_dominance(conn, date(2026, 11, 30), 57.3)
    assert db.dominance_history(conn) == [(date(2026, 11, 30), 57.3)]
    db.save_setup_stats(conn, "stocks", "vcp", {"all": OddsResult(40, 0.5, 1.9, 0.3, False)})
    assert db.get_setup_stats(conn, "stocks", "vcp", "all").n == 40
    assert db.get_setup_stats(conn, "stocks", "vcp", "bull") is None
    assert db.setup_stats_updated(conn, "stocks") is not None


def test_rescale_open_signal_levels(tmp_path):
    conn = db.connect(tmp_path / "t.db")
    run = db.start_run(conn, "stocks", date(2026, 12, 1))
    sid = db.upsert_signal(conn, run, make_signal("AAA"))
    closed = db.upsert_signal(conn, run, make_signal("AAA", d=date(2026, 11, 1)))
    db.update_outcome(conn, closed, TradeOutcome("stop", date(2026, 11, 2), 100, date(2026, 11, 3), 94.9, -1.02, 0, -1, 2))
    assert db.rescale_open_signals(conn, "stocks", "AAA", 0.25) == 1
    s = db.get_signal(conn, sid)
    assert s["entry"] == 25.0 and abs(s["stop"] - 94.9 / 4) < 1e-9 and s["qty"] == 19 * 4
    assert db.get_signal(conn, closed)["entry"] == 100.0


def test_a_dividend_lowers_what_a_position_cost_and_nothing_you_have_to_act_on(tmp_path):
    conn = db.connect(tmp_path / "t.db")
    sid = db.upsert_signal(conn, db.start_run(conn, "stocks", date(2026, 12, 1)), make_signal("AAA"))
    pid = db.add_position(conn, db.get_signal(conn, sid), 100.0, 10, date(2026, 12, 2), None, "")
    before = db.get_position(conn, pid)
    db.rescale_open_positions(conn, "stocks", "AAA", 0.997)
    p = db.get_position(conn, pid)
    assert p["entry"] == 99.7 and p["qty"] == 10 and p["stop"] == before["stop"]


def test_migration_adds_columns_to_phase1_db(tmp_path):
    import sqlite3

    path = tmp_path / "old.db"
    old = sqlite3.connect(path)
    old.executescript("""
    CREATE TABLE signals(id INTEGER PRIMARY KEY AUTOINCREMENT, run_id INTEGER, market TEXT NOT NULL, symbol TEXT NOT NULL,
      setup TEXT NOT NULL, signal_date TEXT NOT NULL, status TEXT NOT NULL, score REAL, breakdown_json TEXT, entry_type TEXT,
      entry REAL, stop REAL, target_2r REAL, target_3r REAL, qty REAL, risk_amount REAL, position_value REAL,
      odds_symbol_json TEXT, odds_setup_json TEXT, checks_json TEXT, reasons_json TEXT, created_at TEXT,
      UNIQUE(market, symbol, setup, signal_date));
    INSERT INTO signals(market, symbol, setup, signal_date, status, score, breakdown_json, odds_symbol_json, checks_json, reasons_json)
      VALUES ('stocks','OLD','vcp','2026-11-01','watch',60,'{}','{"n":0}','{}','[]');
    """)
    old.commit()
    old.close()
    conn = db.connect(path)
    cols = {r[1] for r in conn.execute("PRAGMA table_info(signals)")}
    assert {"context_json", "vetoed"} <= cols
    s = db.get_signal(conn, 1)
    assert s["context"] is None and s["vetoed"] is False


def test_vetoed_no_buy_is_tracked(tmp_path):
    conn = db.connect(tmp_path / "t.db")
    run = db.start_run(conn, "stocks", date(2026, 12, 1))
    sig = make_signal("VET", status="no_buy")
    sig.vetoed, sig.context = True, {"vetoed": True}
    vid = db.upsert_signal(conn, run, sig)
    plain = db.upsert_signal(conn, run, make_signal("PLN", status="no_buy"))
    assert db.get_signal(conn, vid)["outcome"]["state"] == "pending"
    assert db.get_signal(conn, vid)["context"] == {"vetoed": True}
    assert db.get_signal(conn, plain)["outcome"] is None


def test_sentiment_baseline_median(tmp_path):
    conn = db.connect(tmp_path / "t.db")
    for i, rate in enumerate([1.0, 2.0, 3.0, 10.0, 4.0]):
        db.add_sentiment_snapshot(conn, "stocks", "AAA", date(2026, 11, 20 + i), rate)
    assert db.sentiment_baseline(conn, "stocks", "AAA", date(2026, 12, 1)) == (3.0, 5)
    assert db.sentiment_baseline(conn, "stocks", "AAA", date(2026, 11, 22)) == (1.5, 2)
    assert db.sentiment_baseline(conn, "stocks", "ZZZ", date(2026, 12, 1)) == (None, 0)


def test_sizing_roundtrip_and_missing(tmp_path):
    conn = db.connect(tmp_path / "t.db")
    run = db.start_run(conn, "stocks", date(2026, 12, 1))
    s = make_signal("SZ")
    s.sizing = {"capital": 10000, "risk_pct": 1.0, "effective_risk_pct": 0.5, "exposure_ceiling": 29.0,
                "entries": "reduced"}
    sid = db.upsert_signal(conn, run, s)
    assert db.get_signal(conn, sid)["sizing"]["effective_risk_pct"] == 0.5
    old = db.upsert_signal(conn, run, make_signal("OLD2"))
    assert db.get_signal(conn, old)["sizing"] is None
    cols = {r[1] for r in conn.execute("PRAGMA table_info(signals)")}
    assert "sizing_json" in cols


def test_events_crud(tmp_path):
    conn = db.connect(tmp_path / "t.db")
    a = db.add_event(conn, "stocks", "ABSI", date(2026, 12, 8), "clinical", "Phase 1 readout at ASH", True)
    db.add_event(conn, "stocks", "NVDA", date(2026, 12, 20), "conference", "CES keynote", False)
    db.add_event(conn, "crypto", "SOL", date(2026, 11, 1), "other", "past", True)
    ev = db.list_events(conn, symbol="ABSI", market="stocks")
    assert ev == [{"id": a, "market": "stocks", "symbol": "ABSI", "day": "2026-12-08", "kind": "clinical",
                   "note": "Phase 1 readout at ASH", "block": True, "created_at": ev[0]["created_at"]}]
    assert [e["symbol"] for e in db.list_events(conn, start=date(2026, 12, 1))] == ["ABSI", "NVDA"]
    assert [e["symbol"] for e in db.list_events(conn, end=date(2026, 12, 10))] == ["SOL", "ABSI"]
    assert db.delete_event(conn, a) is True and db.delete_event(conn, a) is False


def test_action_column_and_derived_for_old_signals(tmp_path):
    conn = db.connect(tmp_path / "t.db")
    run = db.start_run(conn, "stocks", date(2026, 12, 1))
    s = make_signal("NEW")
    s.action = "buy_half"
    a = db.upsert_signal(conn, run, s)
    b = db.upsert_signal(conn, run, make_signal("OLD", status="watch"))
    assert db.get_signal(conn, a)["action"] == "buy_half"
    assert db.get_signal(conn, b)["action"] == "wait"  # no stored action → derived from status


def test_alerts_deduplicated_and_dismissed_stay_dismissed(tmp_path):
    conn = db.connect(tmp_path / "t.db")
    run = db.start_run(conn, "stocks", date(2026, 12, 1))
    sid = db.upsert_signal(conn, run, make_signal("AAA"))
    pid = db.add_position(conn, db.get_signal(conn, sid), 100.0, 10, date(2026, 12, 2), "Technology")
    alert = {"kind": "bad_news", "key": "headline", "level": "review", "text": "Review — news"}
    assert db.add_alert(conn, pid, alert) is True and db.add_alert(conn, pid, alert) is False
    aid = db.get_position(conn, pid)["alerts"][0]["id"]
    assert db.dismiss_alert(conn, pid, aid) is True
    assert db.add_alert(conn, pid, alert) is False and db.get_position(conn, pid)["alerts"] == []


def test_exit_mode_direction_columns_default(tmp_path):
    conn = db.connect(tmp_path / "t.db")
    run = db.start_run(conn, "stocks", date(2026, 12, 1))
    sid = db.upsert_signal(conn, run, make_signal("AAA"))
    s = db.get_signal(conn, sid)
    assert s["exit_mode"] == "fixed" and s["direction"] == "long"
    conn.execute("UPDATE signals SET exit_mode = NULL, direction = NULL WHERE id = ?", (sid,))
    s = db.get_signal(conn, sid)
    assert s["exit_mode"] == "fixed" and s["direction"] == "long"
    o = db.open_outcomes(conn)[0]
    assert o["exit_mode"] == "fixed" and o["direction"] == "long"



def test_odds_used_roundtrip(tmp_path):
    conn = db.connect(tmp_path / "t.db")
    run = db.start_run(conn, "stocks", date(2026, 12, 1))
    s = make_signal("AAA")
    s.odds_used = OddsResult(1626, 0.47, 1.6, 0.21, False, bucket="all")
    sid = db.upsert_signal(conn, run, s)
    got = db.get_signal(conn, sid)["odds_used"]
    assert got["win_rate"] == 0.47 and got["expectancy"] == 0.21
    old = db.upsert_signal(conn, run, make_signal("OLD"))
    assert db.get_signal(conn, old)["odds_used"] is None


def test_pre_per_market_overrides_are_copied_to_crypto_once(tmp_path):
    conn = db.connect(tmp_path / "t.db")
    db.put_overrides(conn, {"plan.exit_mode": "chandelier", "scoring.weights.setup": 40, "odds.max_bars": 25})
    db.migrate_market_overrides(conn)
    ov = db.get_overrides(conn)
    assert ov["crypto_overrides.plan.exit_mode"] == "chandelier"
    assert ov["crypto_overrides.scoring.weights.setup"] == 40 and "crypto_overrides.odds.max_bars" not in ov
    db.put_overrides(conn, {"crypto_overrides.plan.exit_mode": "fixed"})   # a later choice is never overwritten
    db.migrate_market_overrides(conn)
    assert db.get_overrides(conn)["crypto_overrides.plan.exit_mode"] == "fixed"


def test_the_core_book_takes_over_from_the_multi_asset_trend_once(tmp_path):
    from app import alpaca_portfolios as ap
    conn = db.connect(tmp_path / "t.db")
    ap.ledger(conn)
    conn.execute("INSERT INTO alpaca_portfolio VALUES ('trend_portfolio', 'SPY', 'stocks', 5, 'x')")
    risk = "strategies.{}.risk.{}".format
    db.put_overrides(conn, {"strategies.trend_portfolio.capital_pct": 20, "strategies.trend_portfolio.sma_days": 150,
                            risk("pullback", "per_trade_pct"): 0.5, risk("pullback", "max_positions"): 4,
                            risk("high52", "per_trade_pct"): 0.75, risk("high52", "max_positions"): 4})
    db.migrate_core_book(conn)
    assert db.get_overrides(conn) == {"strategies.core_book.capital_pct": 20, risk("high52", "per_trade_pct"): 0.75,
                                      risk("high52", "max_positions"): 4}          # old Normal → the new default; own choices stay
    assert ap.ledger(conn) == {("core_book", "SPY"): 5.0}
    db.put_overrides(conn, {risk("pullback", "per_trade_pct"): 0.5, risk("pullback", "max_positions"): 4})
    db.migrate_core_book(conn)                                                      # a later choice is never touched
    assert db.get_overrides(conn)[risk("pullback", "max_positions")] == 4
