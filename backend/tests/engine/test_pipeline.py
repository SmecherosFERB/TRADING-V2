from datetime import date, datetime
from types import SimpleNamespace
from zoneinfo import ZoneInfo

import pandas as pd
import pytest

from app import db
from app.engine.pipeline import Context, run_market
from app.providers.base import SourceError
from app.store import BarStore
from tests.engine.setups.helpers import breakout_series
from tests.factories import make_bars

NOW = datetime(2026, 12, 1, 18, 0, tzinfo=ZoneInfo("America/New_York"))
SESSION = date(2026, 12, 1)



# These tests use a fake stock (BRK) that makes a 52-week high; that setup is off for stocks by default since
# 2026-12-13 (double-cost check), so the pipeline tests switch it on to keep testing the machinery.
BASE = {"strategies.high52.markets.stocks": True, "strategies.momentum_portfolio.markets.stocks": True}   # both off by default since 2026-12-13


@pytest.fixture(autouse=True)
def _high52_on_for_stocks():
    from app.config import set_overrides
    set_overrides(BASE)
    yield
    set_overrides({})

def _end_at_session(df):
    df = df.copy()
    df.index = pd.bdate_range(end=SESSION, periods=len(df), name="date")
    return df


SERIES = {
    "SPY": _end_at_session(make_bars([100 * 1.001**i for i in range(400)])),
    "QQQ": _end_at_session(make_bars([100 * 1.0012**i for i in range(400)])),
    "BRK": _end_at_session(breakout_series(2.0)),
    "AAA": _end_at_session(make_bars([200 * 0.999**i for i in range(300)])),
    "BBB": _end_at_session(make_bars([150 * 0.9985**i for i in range(300)])),
    "CCC": _end_at_session(make_bars([80 * 0.998**i for i in range(300)])),
    # the Core book's ETFs: downloaded with the stocks run, never scanned
    **{sym: _end_at_session(make_bars([50 * (1.0005 + k / 10000) ** i for i in range(300)]))
       for k, sym in enumerate(("EFA", "EEM", "TLT", "IEF", "GLD", "DBC", "VNQ", "BIL"))},
}


def fake_fetch_stock(symbol, start=None):
    df = SERIES[symbol]
    return (df if start is None else df[df.index >= pd.Timestamp(start)]), "fake"


def fail(*a, **k):
    raise SourceError("down")


def fake_macro(ok=True):
    if not ok:
        return SimpleNamespace(fetch_breadth=fail, fetch_uptrend=fail, fetch_vix=fail,
                               fetch_btc_dominance=fail, fetch_funding=fail)
    vix = pd.Series([14.0] * 30, index=pd.bdate_range(end=SESSION, periods=30))
    return SimpleNamespace(fetch_breadth=fail, fetch_uptrend=fail, fetch_vix=lambda: vix,
                           fetch_btc_dominance=fail, fetch_funding=lambda bases: {})


def no_earnings(symbols, today):
    return {}


def no_news(symbol, market, now, lookback):
    return []


def neutral_sentiment(symbol, market):
    return {"bullish": 12, "bearish": 8, "tagged": 20, "messages": 30, "msgs_per_hour": 4.0}


def ctx(tmp_path, fetch=fake_fetch_stock, macro=None, earnings=no_earnings, news=no_news,
        sentiment=neutral_sentiment):
    return Context(
        store=BarStore(tmp_path / "bars"), conn=db.connect(tmp_path / "t.db"), now=NOW,
        fetch_stock=fetch, universe_fn=lambda m, wl: (["AAA", "BBB", "BRK", "CCC"], "fake"),
        macro=macro or fake_macro(), max_workers=2,
        fetch_earnings=earnings, fetch_news=news, fetch_sentiment=sentiment, context_delay=0,
        fetch_dilution_news=None, fetch_filings=None, fetch_profile=None,
    )


def test_pipeline_end_to_end_offline(tmp_path):
    c = ctx(tmp_path)
    summary = run_market("stocks", c)
    assert summary["session_date"] == "2026-12-01"
    assert summary["universe"] == 4 and summary["failed_symbols"] == []
    assert c.store.load("stocks", "TLT") is not None                                  # Core book asset downloaded
    assert not any(x["symbol"] == "TLT" for x in db.list_signals(c.conn))             # …but never scanned
    assert "momentum_portfolio:stocks" in summary["portfolio_decisions"]              # live tracking started
    assert db.portfolio_decisions(c.conn, "momentum_portfolio:stocks")[0]["decided_on"] == "2026-12-01"
    stored = db.list_signals(c.conn)
    assert any(s["symbol"] == "BRK" and s["setup"] == "high52" for s in stored)
    s = db.get_signal(c.conn, stored[0]["id"])
    assert s["entry"] > s["stop"] > 0 and s["qty"] >= 0
    assert "n" in s["odds_symbol"]
    assert s["context"]["score_weights"] == {"setup": 30, "relative_strength": 20, "history": 25, "liquidity": 10,
                                             "regime": 15}   # the weights the score was computed with
    assert db.last_ok_run(c.conn, "stocks")["session_date"] == SESSION
    assert db.latest_regime(c.conn, "stocks") is not None
    assert db.setup_stats_updated(c.conn, "stocks") is not None


def test_pipeline_survives_partial_fetch_failures(tmp_path):
    def flaky(symbol, start=None):
        if symbol in ("AAA", "QQQ"):
            raise SourceError("rate limited")
        return fake_fetch_stock(symbol, start)

    c = ctx(tmp_path, fetch=flaky, macro=fake_macro(ok=False))
    summary = run_market("stocks", c)
    assert sorted(summary["failed_symbols"]) == ["AAA", "QQQ"]
    reg = db.latest_regime(c.conn, "stocks")
    assert reg["confidence"] == "low" and reg["entries"] != "yes"
    assert db.last_ok_run(c.conn, "stocks") is not None


def test_pipeline_records_failed_run(tmp_path):
    c = ctx(tmp_path)
    c.universe_fn = fail
    with pytest.raises(SourceError):
        run_market("stocks", c)
    runs = c.conn.execute("select status from runs").fetchall()
    assert [r[0] for r in runs] == ["failed"]


def test_open_outcome_symbol_outside_universe_is_still_tracked(tmp_path):
    from tests.test_db import make_signal

    c = ctx(tmp_path)
    old = _end_at_session(make_bars([12.0] * 40 + [12.0, 9.0, 9.0]))  # gaps through the stop
    SERIES["OLD"] = old
    try:
        run = db.start_run(c.conn, "stocks", date(2026, 11, 20))
        sig = make_signal("OLD", d=old.index[-3].date(), entry_type="next_open")
        sig.plan.entry, sig.plan.stop, sig.plan.target_2r = 12.0, 11.0, 14.0
        sid = db.upsert_signal(c.conn, run, sig)
        run_market("stocks", c)
        assert db.get_signal(c.conn, sid)["outcome"]["state"] == "stop"
    finally:
        del SERIES["OLD"]


def test_split_rescales_open_signal_levels(tmp_path):
    from tests.test_db import make_signal

    c = ctx(tmp_path)
    pre_split = SERIES["AAA"].copy()
    pre_split[["open", "high", "low", "close"]] *= 4
    c.store.save("stocks", "AAA", pre_split.iloc[:-2])
    run = db.start_run(c.conn, "stocks", date(2026, 11, 20))
    sid = db.upsert_signal(c.conn, run, make_signal("AAA", d=SESSION))
    run_market("stocks", c)
    assert db.get_signal(c.conn, sid)["entry"] == pytest.approx(25.0)


def test_pipeline_run_logs_are_tagged(tmp_path):
    import logging

    from app.logs import install_logging

    h = install_logging(tmp_path / "t.db")
    try:
        c = ctx(tmp_path)
        run_market("stocks", c)
        run_id = c.conn.execute("select max(id) from runs").fetchone()[0]
        msgs = [r["message"] for r in db.query_logs(c.conn, run_id=run_id, limit=1000)]
        assert any(m.startswith("run finished") for m in msgs)
        assert any(m.startswith("signal BRK high52") for m in msgs)
    finally:
        logging.getLogger().removeHandler(h)


def test_disabled_strategy_is_skipped(tmp_path):
    from app.config import set_overrides

    set_overrides({**BASE, "strategies.high52.enabled": False})
    c = ctx(tmp_path)
    run_market("stocks", c)
    assert not any(s["setup"] == "high52" for s in db.list_signals(c.conn))


def test_strategy_off_for_one_market_only(tmp_path):
    from app.config import set_overrides
    from app.engine.pipeline import enabled_setups

    set_overrides({**BASE, "strategies.high52.markets.crypto": False})
    assert "high52" in enabled_setups("stocks") and "high52" not in enabled_setups("crypto")
    set_overrides({})
    assert "pullback" in enabled_setups("stocks") and "pullback" not in enabled_setups("crypto")  # the default


def _brk(c):
    return next(x for x in db.list_signals(c.conn) if x["symbol"] == "BRK" and x["setup"] == "high52")


def test_pipeline_applies_earnings_veto_and_context(tmp_path):
    def earnings(symbols, today):
        return {"BRK": date(2026, 12, 3)}  # 2 trading days after Tue 2026-12-01

    def news(symbol, market, now, lookback):
        return [{"title": "BRK wins big contract", "link": "https://e/1", "source": "Yahoo Finance",
                 "published": "2026-11-30T12:00:00+00:00"}]

    c = ctx(tmp_path, earnings=earnings, news=news)
    run_market("stocks", c)
    s = db.get_signal(c.conn, _brk(c)["id"])
    assert s["status"] == "no_buy" and s["vetoed"] is True
    assert s["reasons"][0].startswith("Earnings on Dec 3")
    assert s["context"]["news"][0]["title"] == "BRK wins big contract"
    assert s["outcome"]["state"] == "pending"


def test_pipeline_context_sources_down_do_not_block(tmp_path):
    def boom(*a, **k):
        raise RuntimeError("down")

    c = ctx(tmp_path, earnings=boom, news=boom, sentiment=boom)
    run_market("stocks", c)
    s = db.get_signal(c.conn, _brk(c)["id"])
    assert s["vetoed"] is False
    assert s["context"]["unavailable"] == ["earnings", "news", "stocktwits"]


def test_pipeline_stocktwits_429_stops_calls(tmp_path):
    import requests

    calls = []

    def limited(symbol, market):
        calls.append(symbol)
        resp = requests.Response()
        resp.status_code = 429
        raise requests.HTTPError("429 Too Many Requests", response=resp)

    c = ctx(tmp_path, sentiment=limited)
    summary = run_market("stocks", c)
    assert len(calls) == 1
    assert db.last_ok_run(c.conn, "stocks") is not None and summary["signals"]


def test_already_no_buy_candidates_are_not_counted_as_vetoed(tmp_path):
    down = _end_at_session(make_bars([300 * 0.997**i for i in range(400)]))
    old_spy, old_qqq = SERIES["SPY"], SERIES["QQQ"]
    SERIES["SPY"] = SERIES["QQQ"] = down
    try:
        c = ctx(tmp_path, macro=fake_macro(ok=False), earnings=lambda s, t: {"BRK": date(2026, 12, 3)})
        run_market("stocks", c)
        assert db.latest_regime(c.conn, "stocks")["entries"] == "no"
        s = db.get_signal(c.conn, _brk(c)["id"])
        assert s["status"] == "no_buy" and s["vetoed"] is False and s["outcome"] is None
    finally:
        SERIES["SPY"], SERIES["QQQ"] = old_spy, old_qqq


def test_news_breaker_after_three_consecutive_failures(tmp_path):
    from app.engine.pipeline import _gather_context
    from app.models import Candidate

    calls = []

    def bad_news(symbol, market, now, lookback):
        calls.append(symbol)
        raise RuntimeError("timeout")

    c = ctx(tmp_path, news=bad_news)
    items = [{"cand": Candidate(f"S{i}", "stocks", "vcp", SESSION, "buy_stop", 100, 95, 2, 0.8, {}, 5e7)}
             for i in range(6)]
    out = _gather_context("stocks", items, c, SESSION)
    assert len(calls) == 3
    assert all("news" in v[0]["unavailable"] for v in out.values())


def test_pipeline_falls_back_to_all_bucket(tmp_path):
    from app.models import OddsResult

    c = ctx(tmp_path)
    for setup in ("vcp", "momentum_burst", "pullback", "high52"):
        db.save_setup_stats(c.conn, "stocks", setup, {
            "all": OddsResult(40, 0.5, 1.8, 0.3, False, bucket="all"),
            "bull": OddsResult(0, None, None, None, True, bucket="bull"),
            "bear": OddsResult(0, None, None, None, True, bucket="bear")})
    from app.engine.pipeline import _rules_fingerprint

    db.set_meta(c.conn, "stats_rules.stocks", _rules_fingerprint("stocks"))  # injected stats are current
    run_market("stocks", c)
    s = db.get_signal(c.conn, _brk(c)["id"])
    assert s["odds_setup"]["bucket"] == "all" and s["odds_setup"]["n"] == 40


def test_pick_setup_odds_both_small_returns_larger(tmp_path):
    from app.engine.pipeline import pick_setup_odds
    from app.models import OddsResult

    conn = db.connect(tmp_path / "t.db")
    assert pick_setup_odds(conn, "stocks", "vcp", "bull") is None
    db.save_setup_stats(conn, "stocks", "vcp", {"all": OddsResult(12, 0.5, 1.8, 0.3, False, bucket="all"),
                                                "bull": OddsResult(5, 0.5, 1.8, 0.3, True, bucket="bull")})
    assert pick_setup_odds(conn, "stocks", "vcp", "bull").n == 12


def test_pick_setup_odds_labels_bucket_and_legacy_rows_are_stale(tmp_path):
    import json

    from app.engine.pipeline import pick_setup_odds
    from app.models import OddsResult

    conn = db.connect(tmp_path / "t.db")
    db.save_setup_stats(conn, "stocks", "vcp", {"all": OddsResult(40, 0.5, 1.8, 0.3, False),
                                                "bull": OddsResult(0, None, None, None, True)})
    picked = pick_setup_odds(conn, "stocks", "vcp", "bull")
    assert picked.n == 40 and picked.bucket == "all"
    assert db.setup_stats_has_legacy(conn, "stocks") is True
    row = conn.execute("select json from setup_stats where bucket='all'").fetchone()[0]
    assert "bucket" not in json.loads(row) or json.loads(row)["bucket"] is None



def test_pipeline_applies_event_veto(tmp_path):
    c = ctx(tmp_path)
    db.add_event(c.conn, "stocks", "BRK", date(2026, 12, 2), "regulatory", "FDA decision", True)
    run_market("stocks", c)
    s = db.get_signal(c.conn, _brk(c)["id"])
    assert s["vetoed"] is True and s["reasons"][0].startswith("Event: regulatory — FDA decision on Dec 2")
    assert s["context"]["events"][0]["note"] == "FDA decision"



def test_dilution_search_breaker_after_repeated_failures(tmp_path):
    calls = []

    def boom(symbol, now):
        calls.append(symbol)
        raise RuntimeError("google 429")

    c = ctx(tmp_path)
    c.fetch_dilution_news = boom
    syms = [f"S{i}" for i in range(6)]
    from app.engine.pipeline import _gather_context
    from app.models import Candidate

    short = [{"cand": Candidate(s, "stocks", "vcp", date(2026, 12, 1), "buy_stop", 10, 9, 1, 0.5, {}, 1e7)}
             for s in syms]
    _gather_context("stocks", short, c, date(2026, 12, 1))
    assert len(calls) == 3


def test_symbol_with_data_error_is_skipped(tmp_path):
    bad = SERIES["BRK"].copy()
    bad.iloc[-3, bad.columns.get_loc("high")] = bad["close"].iloc[-3] * 0.9

    def fetch(symbol, start=None):
        if symbol == "BRK":
            return (bad if start is None else bad[bad.index >= pd.Timestamp(start)]), "fake"
        return fake_fetch_stock(symbol, start)

    c = ctx(tmp_path, fetch=fetch)
    summary = run_market("stocks", c)
    assert not any(s["symbol"] == "BRK" for s in db.list_signals(c.conn))
    assert summary["data_errors"] == 1
    assert [i["symbol"] for i in db.latest_data_issues(c.conn, "stocks") if i["severity"] == "error"] == ["BRK"]


def test_benchmark_error_does_not_skip_regime(tmp_path):
    bad = SERIES["SPY"].copy()
    bad.iloc[-3, bad.columns.get_loc("high")] = bad["close"].iloc[-3] * 0.9

    def fetch(symbol, start=None):
        if symbol == "SPY":
            return (bad if start is None else bad[bad.index >= pd.Timestamp(start)]), "fake"
        return fake_fetch_stock(symbol, start)

    c = ctx(tmp_path, fetch=fetch)
    run_market("stocks", c)
    assert db.latest_regime(c.conn, "stocks") is not None
    assert any(s["symbol"] == "BRK" for s in db.list_signals(c.conn))



def test_filing_veto_applied_and_breaker(tmp_path):
    c = ctx(tmp_path)
    c.fetch_filings = lambda s: [{"form": "424B5", "filed": "2026-11-25", "period": None}]
    run_market("stocks", c)
    s = db.get_signal(c.conn, _brk(c)["id"])
    assert s["vetoed"] and s["reasons"][0] == "Filing: 424B5 (share offering) filed Nov 25"
    calls = []

    def boom(symbol):
        calls.append(symbol)
        raise RuntimeError("nasdaq down")

    from app.engine.pipeline import _gather_context
    from app.models import Candidate

    c2 = ctx(tmp_path / "b")
    c2.fetch_filings = boom
    short = [{"cand": Candidate(f"S{i}", "stocks", "vcp", date(2026, 12, 1), "buy_stop", 10, 9, 1, 0.5, {}, 1e7)}
             for i in range(6)]
    out = _gather_context("stocks", short, c2, date(2026, 12, 1))
    assert len(calls) == 3 and "filings" in out[("S0", "vcp")][0]["unavailable"]


def test_validation_saved_on_stats_refresh(tmp_path):
    c = ctx(tmp_path)
    run_market("stocks", c)
    v = db.get_validation(c.conn, "stocks")
    assert set(v) >= {"pullback", "high52"}
    assert "periods" in v["pullback"] and "calibration" in v["pullback"] and "updated_at" in v["pullback"]



def test_bad_bar_triggers_full_redownload(tmp_path):
    c = ctx(tmp_path)
    good = SERIES["BRK"]
    bad = good.copy()
    bad.iloc[-20, bad.columns.get_loc("high")] = bad["close"].iloc[-20] * 0.9
    c.store.save("stocks", "BRK", bad.iloc[:-1])
    full_calls = []

    def fetch(symbol, start=None):
        if symbol == "BRK" and start is None:
            full_calls.append(symbol)
        return fake_fetch_stock(symbol, start)

    c.fetch_stock = fetch
    summary = run_market("stocks", c)
    assert full_calls == ["BRK"] and summary["data_errors"] == 0
    assert any(s["symbol"] == "BRK" for s in db.list_signals(c.conn))


def test_pipeline_stores_action_and_sector(tmp_path):
    c = ctx(tmp_path)
    c.fetch_profile = lambda s: {"sector": "Technology"}
    run_market("stocks", c)
    s = db.get_signal(c.conn, _brk(c)["id"])
    assert s["context"]["sector"] == "Technology"
    assert s["action"] in ("buy", "buy_half", "wait")


def test_pipeline_checks_open_positions(tmp_path):
    c = ctx(tmp_path)
    run_market("stocks", c)
    s = db.get_signal(c.conn, _brk(c)["id"])
    pid = db.add_position(c.conn, s, s["entry"], 10, date(2026, 11, 2), None)
    c.fetch_filings = lambda sym: [{"form": "424B5", "filed": "2026-11-30", "period": None}]
    summary = run_market("stocks", c)
    kinds = {a["kind"] for a in db.get_position(c.conn, pid)["alerts"]}
    assert "offering" in kinds and summary["position_alerts"] >= 1



def test_split_rescales_open_positions(tmp_path):
    c = ctx(tmp_path)
    pre_split = SERIES["AAA"].copy()
    pre_split[["open", "high", "low", "close"]] *= 4
    c.store.save("stocks", "AAA", pre_split.iloc[:-2])
    run = db.start_run(c.conn, "stocks", date(2026, 11, 20))
    from tests.test_db import make_signal

    sid = db.upsert_signal(c.conn, run, make_signal("AAA", d=date(2026, 11, 20)))
    pid = db.add_position(c.conn, db.get_signal(c.conn, sid), 100.0, 10, date(2026, 11, 23), None)
    run_market("stocks", c)
    p = db.get_position(c.conn, pid)
    assert p["entry"] == pytest.approx(25.0) and p["qty"] == pytest.approx(40) and p["initial_stop"] == pytest.approx(94.9 / 4)


def test_position_symbols_are_downloaded(tmp_path):
    from tests.test_db import make_signal

    zzz = _end_at_session(make_bars([50 * 1.001**i for i in range(300)]))
    calls = []

    def fetch(symbol, start=None):
        calls.append(symbol)
        if symbol == "ZZZ":
            return (zzz if start is None else zzz[zzz.index >= pd.Timestamp(start)]), "fake"
        return fake_fetch_stock(symbol, start)

    c = ctx(tmp_path, fetch=fetch)
    run = db.start_run(c.conn, "stocks", date(2026, 11, 1))
    sid = db.upsert_signal(c.conn, run, make_signal("ZZZ", status="no_buy", d=date(2026, 11, 2)))
    db.add_position(c.conn, db.get_signal(c.conn, sid), 50.0, 10, date(2026, 11, 3), None)
    run_market("stocks", c)
    assert "ZZZ" in calls and c.store.load("stocks", "ZZZ") is not None


def test_bad_news_item_does_not_fail_the_run(tmp_path, monkeypatch):
    c = ctx(tmp_path)
    run_market("stocks", c)
    s = db.get_signal(c.conn, _brk(c)["id"])
    db.add_position(c.conn, s, s["entry"], 10, date(2026, 11, 2), None)

    def broken(*a, **k):
        raise KeyError("title")

    monkeypatch.setattr("app.engine.pipeline.news_alerts", broken)
    run_market("stocks", c)
    assert db.last_ok_run(c.conn, "stocks")["id"] == c.conn.execute("select max(id) from runs").fetchone()[0]


def test_pipeline_passes_bucket_odds_to_gate(tmp_path, monkeypatch):
    from app.models import OddsResult

    seen = []

    def spy(status, reasons, bucket_odds, market=None):
        seen.append(bucket_odds)
        return status, reasons

    monkeypatch.setattr("app.engine.pipeline.apply_gate", spy)
    c = ctx(tmp_path)
    run_market("stocks", c)  # first run computes setup stats
    db.save_setup_stats(c.conn, "stocks", "high52", {"bull": OddsResult(40, 0.4, 1.5, -0.05, False, bucket="bull")})
    seen.clear()
    run_market("stocks", c)
    assert any(b is not None and b.expectancy == -0.05 for b in seen)


def test_stats_recompute_when_rules_change(tmp_path):
    from app.config import set_overrides

    c = ctx(tmp_path)
    run_market("stocks", c)
    first = db.setup_stats_updated(c.conn, "stocks")
    summary = run_market("stocks", c)
    assert summary["setup_stats_refreshed"] is False and db.setup_stats_updated(c.conn, "stocks") == first
    set_overrides({**BASE, "plan.exit_mode": "chandelier"})  # e.g. a new default after an app update
    summary = run_market("stocks", c)
    assert summary["setup_stats_refreshed"] is True


def test_stats_recompute_after_update_without_fingerprint(tmp_path):
    c = ctx(tmp_path)
    run_market("stocks", c)
    c.conn.execute("DELETE FROM settings WHERE key LIKE 'meta.stats_rules.%'")  # database from before this version
    c.conn.commit()
    assert run_market("stocks", c)["setup_stats_refreshed"] is True


def test_rules_fingerprint_ignores_settings_that_do_not_change_simulated_trades():
    from app.config import set_overrides
    from app.engine.pipeline import _rules_fingerprint

    base = _rules_fingerprint("stocks")
    for key, val in (("plan.reduced_risk_mult", 0.3), ("plan.wide_stop_pct", 12), ("odds.mc_paths", 500),
                     ("odds.require_positive_bucket", True), ("plan.max_position_pct", 30)):
        set_overrides({**BASE, key: val})
        assert _rules_fingerprint("stocks") == base, key
    for key, val in (("plan.exit_mode", "fixed"), ("odds.max_bars", 30), ("validation.recent_years", 2),
                     ("plan.trigger_buffer", 0.002), ("costs.stocks", 0.002)):
        set_overrides({**BASE, key: val})
        assert _rules_fingerprint("stocks") != base, key
    set_overrides({})


def test_meta_rows_are_not_user_settings(tmp_path):
    conn = db.connect(tmp_path / "t.db")
    db.set_meta(conn, "stats_rules.stocks", "abc")
    assert not any(k.startswith("meta.") for k in db.get_settings(conn))


def test_failed_symbols_get_a_retry_pass_and_the_summary_explains_skips(tmp_path, monkeypatch):
    monkeypatch.setattr("app.engine.pipeline.RETRY_PAUSE", 0)
    attempts: dict[str, int] = {}

    def flaky(symbol, start=None):
        attempts[symbol] = attempts.get(symbol, 0) + 1
        if symbol == "AAA" and attempts[symbol] == 1:
            raise SourceError("yahoo: HTTPError: 429; stooq: timeout")   # recovers on the retry pass
        if symbol == "QQQ":
            raise SourceError("yahoo: HTTPError: 429; stooq: ValueError: unexpected stooq payload")
        df, _ = fake_fetch_stock(symbol, start)
        return df, "stooq" if symbol == "BBB" else "yahoo"

    c = ctx(tmp_path, fetch=flaky)
    summary = run_market("stocks", c)
    assert summary["failed_symbols"] == ["QQQ"]
    bars = summary["bars"]
    assert bars["retried"] == 2 and bars["sources"]["stooq"] == 1 and bars["sources"]["yahoo"] >= 3
    assert bars["skipped"] == [{"symbol": "QQQ", "reason": "all sources failed — yahoo: HTTPError: 429; stooq: "
                                                           "ValueError: unexpected stooq payload"}]
    assert isinstance(bars["seconds"], float)
    again = run_market("stocks", ctx(tmp_path, fetch=flaky))        # same session again: nothing re-downloaded
    assert again["bars"]["sources"].get("up to date", 0) >= 4


def test_retry_pass_waits_for_an_open_breaker_and_stale_bars_are_retried(tmp_path, monkeypatch):
    from app.config import set_overrides
    from app.engine import pipeline as pl

    set_overrides({**BASE, "strategies.core_book.enabled": False})  # 6 symbols, as the counts below assume (reset after)
    waits = []
    monkeypatch.setattr(pl.time, "sleep", lambda s: waits.append(s))
    monkeypatch.setattr(pl, "seconds_until_a_source_reopens", lambda: 37.0)
    attempts: dict[str, int] = {}

    def stale_first(symbol, start=None):
        attempts[symbol] = attempts.get(symbol, 0) + 1
        df, _ = fake_fetch_stock(symbol, start)
        if symbol == "AAA" and attempts[symbol] == 1:
            return df.iloc[:-1], "stooq"                      # backup without the session's bar yet
        if symbol == "BBB":
            return df.iloc[:-1], "stooq"                      # never gets it
        return df, "yahoo"

    summary = run_market("stocks", ctx(tmp_path, fetch=stale_first))
    bars = summary["bars"]
    assert waits and waits[0] == 37.0                          # waited for the source to come back
    assert attempts["AAA"] == 2 and bars["retried"] == 2
    assert bars["skipped"] == [{"symbol": "BBB", "reason": "no bar for 2026-12-01 from stooq"}]
    assert bars["skipped_count"] == 1 and bars["incomplete"] is True    # 1 of 6 symbols > 10%


def test_skipped_list_is_capped(tmp_path, monkeypatch):
    from datetime import date as _date

    from app.engine import pipeline as pl

    monkeypatch.setattr(pl, "MAX_SKIPPED_LISTED", 2)

    def down(symbol, start=None):
        raise SourceError("down")

    _, failed, report = pl._update_bars("stocks", ["A", "B", "C"], ctx(tmp_path, fetch=down), _date(2026, 12, 1))
    assert failed == ["A", "B", "C"] and len(report["skipped"]) == 2 and report["skipped_count"] == 3
    assert pl.PROGRESS["stocks"] == {"done": 3, "total": 3}      # the retry doesn't count twice


def test_run_refreshes_the_earnings_date_of_orders_still_waiting(tmp_path):
    from tests.test_db import make_signal

    asked = []

    def earnings(symbols, today):
        asked.append(list(symbols))
        return {"WAITX": date(2026, 12, 4)}

    c = ctx(tmp_path, earnings=earnings)
    run = db.start_run(c.conn, "stocks", date(2026, 11, 30))
    sid = db.upsert_signal(c.conn, run, make_signal("WAITX", d=date(2026, 11, 30)))   # found before the date was known
    run_market("stocks", c)
    s = db.get_signal(c.conn, sid)
    assert s["outcome"]["state"] == "pending" and s["context"]["earnings_date"] == "2026-12-04"
    assert any("WAITX" in a for a in asked)


def test_a_run_on_frozen_prices_is_flagged_as_stale(tmp_path, monkeypatch):
    import app.alerts as al

    monkeypatch.setattr(al, "is_stale", lambda last, session, market: True)
    summary = run_market("stocks", ctx(tmp_path))
    assert summary["stale_data"].startswith("newest SPY bar is from")


def test_a_fresh_run_is_not_flagged(tmp_path):
    assert "stale_data" not in run_market("stocks", ctx(tmp_path))


def test_the_run_cross_checks_the_benchmark_with_a_second_source(tmp_path):
    c = ctx(tmp_path)
    run_market("stocks", c)                                               # first run fills the store
    spy = c.store.load("stocks", "SPY")["close"]
    c.fetch_second = lambda market, sym: spy * 1.05                       # the other source is 5% off
    summary = run_market("stocks", c)
    assert summary["source_mismatch"][0].startswith("SPY ") and "(-4.76%)" in summary["source_mismatch"][0]
    c.fetch_second = lambda market, sym: spy                              # agrees: nothing to report
    assert "source_mismatch" not in run_market("stocks", c)
    c.fetch_second = lambda market, sym: (_ for _ in ()).throw(TimeoutError())   # unreachable: never fails the run
    assert "source_mismatch" not in run_market("stocks", c)


def test_a_run_without_a_single_price_fails(tmp_path):
    def down(symbol, start=None):
        raise SourceError("no connection")

    c = ctx(tmp_path, fetch=down)
    with pytest.raises(SourceError, match="no prices could be downloaded"):
        run_market("stocks", c)
    assert db.recent_runs(c.conn)[0]["status"] == "failed" and db.last_ok_run(c.conn, "stocks") is None


def test_a_first_start_without_the_coin_list_still_gets_the_portfolios_coins(tmp_path):
    c = ctx(tmp_path)
    asked = []

    def no_list(market, watchlist):
        raise SourceError("coingecko: 429")

    def fetch(symbol, start=None):
        asked.append(symbol)
        return fake_fetch_stock("AAA", start)

    c.universe_fn, c.fetch_crypto = no_list, fetch
    s = run_market("crypto", c)
    assert {"BTC", "ETH"} <= set(asked) and s["universe_source"] == "essentials"
    assert s["bars"]["incomplete"] and not s["setup_stats_refreshed"]           # tried again soon; no statistics from two coins


def test_what_has_money_on_it_is_saved_even_if_the_signals_fail(tmp_path, monkeypatch):
    from app.engine import pipeline

    def broken(*a, **k):
        raise RuntimeError("a signal part broke")
    monkeypatch.setattr(pipeline, "_refresh_setup_stats", broken)
    c = ctx(tmp_path)
    with pytest.raises(RuntimeError):
        run_market("stocks", c)
    assert db.portfolio_decisions(c.conn, "momentum_portfolio:stocks") and db.last_ok_run(c.conn, "stocks") is None


def test_the_months_undervalued_stocks_are_written_down_and_their_prices_kept(tmp_path):
    from tests.engine.test_value import company

    c = ctx(tmp_path)
    c.fetch_stock = lambda s, start=None: fake_fetch_stock("AAA" if s == "DDD" else s, start)
    c.fetch_figures = lambda *_: (_ for _ in ()).throw(ValueError("only 3 companies in the answer"))
    assert "undervalued_lists" not in run_market("stocks", c)                    # a missing source never fails the run
    c.fetch_figures = lambda *_: [company(s, worth=w) for s, w in (("AAA", 9e9), ("DDD", 5e9), ("BBB", 12e9))]
    assert run_market("stocks", c)["undervalued_lists"]["us"] is True
    assert c.store.load("stocks", "DDD") is None                                # not in the list of scanned stocks
    assert run_market("stocks", c)["undervalued_lists"]["us"] is False                 # one list a month
    assert c.store.load("stocks", "DDD") is not None
