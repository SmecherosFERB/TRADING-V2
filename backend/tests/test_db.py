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
