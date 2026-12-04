from datetime import UTC, date, datetime

import pandas as pd
from fastapi.testclient import TestClient

from app import db
from app.api import create_app
from app.export import export_filename, fmt_px, render_signal_markdown
from app.models import RegimeResult, TradeOutcome
from app.scheduler import Runner
from app.store import BarStore
from tests.factories import make_bars
from tests.test_db import make_signal

NOW = datetime(2026, 12, 3, 9, 0, tzinfo=UTC)
HEADINGS = ["## Request", "## Signal", "## Trade plan", "## Historical odds", "## Tracked outcome",
            "## Market regime", "## News & sentiment", "## Price data", "## How this app works"]


def stored_signal(conn, symbol="NVDA", market="stocks", d=date(2026, 12, 1)):
    run = db.start_run(conn, market, d)
    s = make_signal(symbol, d=d, market=market)
    s.context = {"earnings_date": "2027-02-25", "earnings_in_days": 57, "unavailable": [], "vetoed": False,
                 "news": [{"title": "NVDA unveils new chip", "link": "https://e/1", "source": "Yahoo Finance",
                           "published": "2026-11-30T10:00:00+00:00", "tags": ["fda"]}],
                 "sentiment": {"bullish_pct": 0.6, "tagged": 20, "msgs_per_hour": 4.0, "baseline": 5.0,
                               "crowded": False, "label": "neutral"}}
    sid = db.upsert_signal(conn, run, s)
    db.save_regime(conn, RegimeResult(market, d, 66, "Risk-on", 65.6, "yes", "high",
                                      {"trend": {"score": 75, "weight": 25, "detail": "SPY 75/100"}}))
    db.update_outcome(conn, sid, TradeOutcome("open", date(2026, 12, 2), 100, None, None, None, 0.4, -0.2, 1))
    return db.get_signal(conn, sid)


def bars_until(end, n=300, extra=0):
    b = make_bars([100 + i * 0.2 for i in range(n + extra)])
    b.index = pd.bdate_range(end=pd.Timestamp(end) + pd.offsets.BDay(extra), periods=n + extra, name="date")
    return b


def test_sections_in_order(tmp_path):
    conn = db.connect(tmp_path / "t.db")
    s = stored_signal(conn)
    md = render_signal_markdown(s, bars_until("2026-12-01"), db.regime_on(conn, "stocks", date(2026, 12, 1)),
                                NOW, "dev")
    pos = [md.index(h) for h in HEADINGS]
    assert pos == sorted(pos)
    assert "NVDA" in md and fmt_px(s["stop"]) in md and "NVDA unveils new chip" in md and "Monte Carlo" in md
    assert "SPY 75/100" in md and "Earnings" in md


def test_bars_truncated_at_signal_date_and_120_rows(tmp_path):
    conn = db.connect(tmp_path / "t.db")
    s = stored_signal(conn)
    md = render_signal_markdown(s, bars_until("2026-12-01", extra=10), None, NOW, "dev")
    rows = [ln for ln in md.split("## Price data")[1].splitlines() if ln.startswith("| 20")]
    assert len(rows) == 120
    assert max(r.split("|")[1].strip() for r in rows) == "2026-12-01"


def test_missing_bars_context_regime_outcome(tmp_path):
    conn = db.connect(tmp_path / "t.db")
    s = stored_signal(conn)
    s["context"], s["outcome"] = None, None
    md = render_signal_markdown(s, None, None, NOW, "dev")
    for text in ("Price history not available", "No news/sentiment recorded", "Regime not available",
                 "Not tracked"):
        assert text in md


def test_filename_and_crypto(tmp_path):
    conn = db.connect(tmp_path / "t.db")
    assert export_filename({"symbol": "BRK.B", "setup": "vcp", "signal_date": "2026-12-01"}) == \
        "TRADING-V2_BRK.B_vcp_2026-12-01.md"
    s = stored_signal(conn, "SOL", "crypto")
    s["context"]["earnings_date"] = None
    md = render_signal_markdown(s, bars_until("2026-12-01"), None, NOW, "dev")
    assert "Earnings" not in md.split("## News & sentiment")[1].split("## Price data")[0]


def test_small_prices():
    assert fmt_px(0.0000123456) == "0.0000123456"
    assert fmt_px(60430.41) == "60,430.41"
    assert fmt_px(351.194) == "351.19"


def test_export_endpoint(tmp_path):
    client = TestClient(create_app(data_dir=tmp_path, start_scheduler=False, runner=Runner(lambda m: None)))
    conn = db.connect(tmp_path / "trading.db")
    s = stored_signal(conn)
    BarStore(tmp_path / "bars").save("stocks", "NVDA", bars_until("2026-12-01"))
    r = client.get(f"/api/signals/{s['id']}/export.md")
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/markdown")
    assert 'filename="TRADING-V2_NVDA_vcp_2026-12-01.md"' in r.headers["content-disposition"]
    assert "## Price data" in r.text and "| 2026-12-01" in r.text
    assert client.get("/api/signals/9999/export.md").status_code == 404


def _md(tmp_path, mutate=None, bars=None, market="stocks", symbol="NVDA"):
    conn = db.connect(tmp_path / "t.db")
    s = stored_signal(conn, symbol, market)
    if mutate:
        mutate(s)
    return render_signal_markdown(s, bars if bars is not None else bars_until("2026-12-01"), None, NOW, "dev")


def test_closed_outcome_goes_to_hindsight_appendix(tmp_path):
    def closed(s):
        s["outcome"] = {"state": "target", "entry_date": "2026-12-02", "entry_price": 100, "exit_date": "2026-12-09",
                        "exit_price": 110.2, "r": 1.98, "mfe_r": 2.1, "mae_r": -0.3, "bars_held": 6, "updated_at": ""}
    md = _md(tmp_path, closed)
    before = md.split("## How this app works")[0]
    assert "**R:**" not in before and "Target hit" not in before
    tail = md.split("## How this app works")[1]
    assert "## Hindsight" in tail and "do not use" in tail.lower() and "+1.98R" in tail


def test_score_history_source_named(tmp_path):
    from app.models import OddsResult  # noqa: F401

    def small(s):
        s["odds_symbol"]["n"], s["odds_symbol"]["low_sample"] = 4, True
        s["odds_setup"] = {"n": 400, "win_rate": 0.42, "avg_r": 1.5, "expectancy": 0.1, "low_sample": False,
                           "not_triggered": 0, "cases": [], "mc_target_first": None}
    md = _md(tmp_path, small)
    assert "Used for the score: universe history" in md
    assert "not triggered" not in md.split("**Across the universe")[1].split("\n")[0]


def test_bad_bars_do_not_crash(tmp_path):
    b = bars_until("2026-12-01")
    b.iloc[-30, b.columns.get_loc("low")] = 0.0
    b.iloc[-22, b.columns.get_loc("close")] = 0.0
    b.iloc[-40] = float("nan")
    md = _md(tmp_path, bars=b)
    assert "## Price data" in md and "| 2026-12-01" in md


def test_crypto_returns_use_calendar_months(tmp_path):
    idx = pd.date_range(end="2026-12-01", periods=500, freq="D", name="date")
    closes = [100 * (1.001 ** i) for i in range(500)]
    b = make_bars(closes, freq="D")
    b.index = idx
    md = _md(tmp_path, bars=b, market="crypto", symbol="SOL")
    expected = closes[-1] / closes[-1 - 365] - 1
    assert f"12M {expected * 100:.1f}%" in md


def test_settings_values_definitions_and_sentiment_note(tmp_path):
    from app.config import set_overrides

    set_overrides({"odds.trigger_bars": 5, "odds.max_years": 8})

    def no_baseline(s):
        s["breakdown"]["sentiment"] = 0.0
        s["context"]["sentiment"] = {"bullish_pct": 1.0, "tagged": 14, "msgs_per_hour": 0.2, "baseline": None,
                                     "crowded": False, "label": "neutral"}
    md = _md(tmp_path, no_baseline)
    assert "within 5 bars" in md and "last 8 years" in md
    assert "±10" not in md and "| Sentiment | 0.0 | −10…0 |" in md
    assert "Win rate counts trades with R > 0" in md
    assert "crowding not checked yet" in md


def test_filename_sanitized_and_headlines_escaped(tmp_path):
    assert export_filename({"symbol": 'A"B\r\nC', "setup": "vcp", "signal_date": "2026-12-01"}) == \
        "TRADING-V2_A-B--C_vcp_2026-12-01.md"

    def weird(s):
        s["context"]["news"] = [{"title": "Deal [update]\nnow", "link": "https://e/x(1)", "source": "Y",
                                 "published": "2026-11-30T10:00:00+00:00", "tags": []}]
    md = _md(tmp_path, weird)
    assert "[Deal \\[update\\] now](https://e/x%281%29)" in md


def test_export_shows_both_sizings(tmp_path):
    conn = db.connect(tmp_path / "t.db")
    s = stored_signal(conn)
    s["sizing"] = {"capital": 10000, "risk_pct": 1.0, "effective_risk_pct": 0.5, "exposure_ceiling": 29.0,
                   "entries": "reduced"}
    md = render_signal_markdown(s, bars_until("2026-12-01"), None, NOW, "dev", {"capital": 1000, "risk_pct": 2.0})
    assert "Sized on the signal date with capital 10,000, risk 1.0% (effective 0.5% — regime: reduced entries)" in md
    assert "With your current settings (capital 1,000, risk 2.0%" in md
    s["sizing"] = None
    md2 = render_signal_markdown(s, bars_until("2026-12-01"), None, NOW, "dev", {"capital": 1000, "risk_pct": 2.0})
    assert "unknown (signal predates sizing records)" in md2


def test_export_includes_uncertainty_block(tmp_path):
    conn = db.connect(tmp_path / "t.db")
    s = stored_signal(conn)
    md = render_signal_markdown(s, bars_until("2026-12-01"), None, NOW, "dev")
    block = md.split("## Historical odds")[1].split("## Tracked outcome")[0]
    assert "**Uncertainty & warnings**" in block and "95% range" in block


def test_export_enrichment_section(tmp_path):
    conn = db.connect(tmp_path / "t.db")
    s = stored_signal(conn)
    enr = {"profile": {"sector": "Health Technology", "industry": "Biotechnology", "float_shares": 149e6,
                       "premarket_close": 9.56, "premarket_change": -4.5},
           "short": {"shares": 35.66e6, "days_to_cover": 8.3, "settlement_date": "2026-11-13", "pct_float": 0.239},
           "etf": {"symbol": "XBI", "as_of": "2026-12-01", "ret_1m": 0.023, "ret_3m": -0.025, "above_sma50": True,
                   "above_sma200": True, "rs_3m": 0.15},
           "big_moves": [{"date": "2026-11-20", "change": -0.13, "volume_ratio": 2.1, "headlines": []}],
           "unavailable": []}
    md = render_signal_markdown(s, bars_until("2026-12-01"), None, NOW, "dev", None, enr)
    sec = md.split("## Company & sector context")[1].split("## Price data")[0]
    assert "Biotechnology" in sec and "XBI" in sec and "23.9%" in sec and "as of export time" in sec
    assert "2026-11-20" in md.split("## Price data")[1] and "cause not in the free news" in md


def test_export_enrichment_unavailable_and_crypto(tmp_path):
    conn = db.connect(tmp_path / "t.db")
    s = stored_signal(conn)
    md = render_signal_markdown(s, bars_until("2026-12-01"), None, NOW, "dev", None,
                                {"profile": None, "short": None, "etf": None, "big_moves": [],
                                 "unavailable": ["profile", "short_interest", "sector_etf"]})
    assert "unavailable" in md.split("## Company & sector context")[1].split("## Price data")[0]
    c = stored_signal(db.connect(tmp_path / "c.db"), "SOL", "crypto")
    mdc = render_signal_markdown(c, bars_until("2026-12-01"), None, NOW, "dev", None, None)
    assert "Not applicable for crypto" in mdc


def test_export_time_note_and_cap_binding_wording(tmp_path):
    conn = db.connect(tmp_path / "t.db")
    s = stored_signal(conn)
    s["sizing"] = {"capital": 10000, "risk_pct": 1.0, "effective_risk_pct": 1.0, "exposure_ceiling": 29.0,
                   "entries": "yes"}
    md = render_signal_markdown(s, bars_until("2026-12-01"), None, NOW, "dev")
    assert "as of export time" in md.split("## Signal")[0]
    assert "(not binding)" in md
    s["qty"], s["position_value"] = 10, 1000.0  # risk allowed 19 → cap limited it
    s["sizing"]["exposure_ceiling"] = 10.0
    assert "(binding)" in render_signal_markdown(s, bars_until("2026-12-01"), None, NOW, "dev")


def test_export_unknown_bucket_text(tmp_path):
    conn = db.connect(tmp_path / "t.db")
    s = stored_signal(conn)
    s["odds_setup"] = {"n": 400, "win_rate": 0.42, "avg_r": 1.5, "expectancy": 0.1, "low_sample": False,
                       "not_triggered": 0, "cases": [], "mc_target_first": None}
    md = render_signal_markdown(s, bars_until("2026-12-01"), None, NOW, "dev")
    assert "market state not recorded" in md


def test_export_big_moves_search_headlines(tmp_path):
    conn = db.connect(tmp_path / "t.db")
    s = stored_signal(conn)
    enr = {"profile": None, "short": None, "etf": None, "unavailable": [],
           "big_moves": [{"date": "2026-11-16", "change": -0.115, "volume_ratio": 1.9, "headlines": [],
                          "search_headlines": ["Absci Gets Downgraded"]}]}
    md = render_signal_markdown(s, bars_until("2026-12-01"), None, NOW, "dev", None, enr)
    assert "Absci Gets Downgraded" in md and "search results" in md


def test_export_insider_section(tmp_path):
    conn = db.connect(tmp_path / "t.db")
    s = stored_signal(conn)
    enr = {"profile": None, "short": None, "etf": None, "big_moves": [], "unavailable": [],
           "insiders": {"summary": {"buys_3m": 0, "sells_3m": 4, "buys_12m": 17, "sells_12m": 18,
                                    "net_shares_3m": -125865, "net_shares_12m": 448720},
                        "trades": [{"insider": "MCCLAIN SEAN", "relation": "Officer", "date": "2026-10-29",
                                    "type": "Disposition (Non Open Market)", "shares": 79860, "price": 12.1}]}}
    md = render_signal_markdown(s, bars_until("2026-12-01"), None, NOW, "dev", None, enr)
    sec = md.split("## Company & sector context")[1].split("## Price data")[0]
    assert "Insiders" in sec and "MCCLAIN SEAN" in sec and "-125,865" in sec


def test_export_lists_events(tmp_path):
    conn = db.connect(tmp_path / "t.db")
    s = stored_signal(conn)
    events = [{"id": 1, "market": "stocks", "symbol": s["symbol"], "day": "2026-12-08", "kind": "clinical",
               "note": "ASH readout", "block": True}]
    md = render_signal_markdown(s, bars_until("2026-12-01"), None, NOW, "dev", None, None, events=events)
    sec = md.split("## News & sentiment")[1].split("## Company")[0]
    assert "Catalyst calendar" in sec and "2026-12-08" in sec and "ASH readout" in sec and "blocks signals" in sec


def test_export_market_levels_and_session(tmp_path):
    conn = db.connect(tmp_path / "t.db")
    s = stored_signal(conn)
    enr = {"profile": None, "short": None, "etf": None, "big_moves": [], "unavailable": ["session"],
           "market_levels": {"SPY": {"as_of": "2026-12-01", "close": 600.0, "sma50": 580.0, "sma200": 550.0,
                                     "pct_vs_sma50": 0.0345, "pct_vs_sma200": 0.0909, "pct_from_52w_high": -0.012}},
           "session": None}
    md = render_signal_markdown(s, bars_until("2026-12-01"), None, NOW, "dev", None, enr)
    sec = md.split("## Market levels & last session")[1].split("## Price data")[0]
    assert "SPY" in sec and "+3.5%" in sec and "-1.2%" in sec and "QQQ: not in the local cache" in sec
    assert "VWAP" in sec and "unavailable" in sec
    enr["session"] = {"vwap": 10.1234, "high": 10.5, "low": 9.8, "volume": 1234567, "close": 10.2, "bars": 78}
    md = render_signal_markdown(s, bars_until("2026-12-01"), None, NOW, "dev", None, enr)
    assert "VWAP 10.12" in md.split("## Market levels & last session")[1]


def test_export_pullback_rule_text_reflects_options():
    from app.config import set_overrides
    from app.export import setup_rule

    set_overrides({"setups.pullback.max_depth_pct": 0.2, "setups.pullback.require_close_above_sma20": True})
    txt = setup_rule("pullback", "stocks")
    assert "at most 20%" in txt and "close above SMA20" in txt
    set_overrides({})
    txt = setup_rule("pullback", "stocks")
    assert "Optional filters" not in txt and "close above SMA20" not in txt


def test_how_section_mentions_event_and_dilution_windows(tmp_path):
    conn = db.connect(tmp_path / "t.db")
    md = render_signal_markdown(stored_signal(conn), bars_until("2026-12-01"), None, NOW, "dev")
    how = md.split("## How this app works")[1]
    assert "catalyst-calendar events marked as blocking within 5 trading days" in how
    assert "dilution looks back 30 days, other tags 7 days" in how and "Nasdaq (insider trades" in how



def test_pullback_rule_text_says_current_settings_and_keeps_decimals():
    from app.config import set_overrides
    from app.export import setup_rule

    set_overrides({"setups.pullback.max_depth_pct": 0.025})
    txt = setup_rule("pullback", "stocks")
    assert "at most 2.5%" in txt and "current settings" in txt



def test_export_lists_filings(tmp_path):
    conn = db.connect(tmp_path / "t.db")
    s = stored_signal(conn)
    s["context"] = {**(s["context"] or {}), "filings": [{"form": "S-3ASR", "filed": "2026-11-12", "period": None}],
                    "shelf": [{"form": "S-3ASR", "filed": "2026-11-12", "period": None}]}
    md = render_signal_markdown(s, bars_until("2026-12-01"), None, NOW, "dev")
    sec = md.split("## News & sentiment")[1].split("## Company")[0]
    assert "SEC filings" in sec and "2026-11-12 · S-3ASR" in sec and "shelf registration" in sec


def test_export_shows_my_position(tmp_path):
    conn = db.connect(tmp_path / "t.db")
    s = stored_signal(conn)
    position = {"entry": 100.5, "qty": 19, "stop": 96.0, "initial_stop": 94.9, "target": 110.2, "opened_at": "2026-12-02",
                "status": "open", "alerts": [{"level": "sell", "text": "SELL — share offering filed Dec 4 (424B5)"}]}
    md = render_signal_markdown(s, bars_until("2026-12-01"), None, NOW, "dev", position=position)
    sec = md.split("## My position")[1].split("\n## ")[0]
    assert "100.50" in sec and "19" in sec and "SELL — share offering filed Dec 4 (424B5)" in sec


def test_export_exit_rule_and_short_direction(tmp_path):
    from app.config import set_overrides

    conn = db.connect(tmp_path / "t.db")
    s = stored_signal(conn)
    s["exit_mode"] = "partial_trail"
    md = render_signal_markdown(s, bars_until("2026-12-01"), None, NOW, "dev")
    assert "sell half at the 2R target" in md.split("## Trade plan")[1].split("## Historical odds")[0]
    s["direction"] = "short"
    md = render_signal_markdown(s, bars_until("2026-12-01"), None, NOW, "dev")
    assert "Short — start on paper" in md.split("## Signal")[1].split("## Trade plan")[0]
    set_overrides({})



def test_export_trailing_exit_outcome_label():
    from app.export import OUTCOME

    assert OUTCOME["trail"] == "Trailing exit"



def test_export_names_blended_odds(tmp_path):
    from app.config import set_overrides

    set_overrides({"odds.shrink_k": 40})
    conn = db.connect(tmp_path / "t.db")
    s = stored_signal(conn)
    s["odds_used"] = {"n": 1626, "win_rate": 0.47, "expectancy": 0.21, "bucket": "all"}
    md = render_signal_markdown(s, bars_until("2026-12-01"), None, NOW, "dev")
    sec = md.split("## Historical odds")[1].split("## Tracked outcome")[0]
    assert "blend of this symbol's history and the universe history" in sec and "47%" in sec and "+0.21R" in sec
    set_overrides({})



def test_export_short_plan_wording(tmp_path):
    conn = db.connect(tmp_path / "t.db")
    s = stored_signal(conn)
    s.update(direction="short", entry=50.0, stop=53.0, target_2r=44.0, target_3r=41.0, entry_type="buy_stop")
    md = render_signal_markdown(s, bars_until("2026-12-01"), None, NOW, "dev")
    plan = md.split("## Trade plan")[1].split("## Historical odds")[0]
    assert "sell stop: only if price trades down to this level" in plan
    assert "risk 3.00 per unit = 6.0% of entry" in plan and "-3.00" not in plan


def test_export_labels_insider_trade_kinds(tmp_path):
    conn = db.connect(tmp_path / "t.db")
    s = stored_signal(conn)
    trades = [{"insider": "A", "relation": "Officer", "date": "2026-10-29", "type": "Disposition (Non Open Market)",
               "shares": 10, "price": 12.1, "open_market": False, "planned": False},
              {"insider": "B", "relation": "Director", "date": "2026-10-28", "type": "Automatic Sell",
               "shares": 20, "price": 12.0, "open_market": True, "planned": True}]
    enr = {"profile": None, "short": None, "etf": None, "big_moves": [], "unavailable": [],
           "insiders": {"summary": {"buys_3m": 0, "sells_3m": 1, "buys_12m": 0, "sells_12m": 1,
                                    "net_shares_3m": -20, "net_shares_12m": -20}, "trades": trades}}
    md = render_signal_markdown(s, bars_until("2026-12-01"), None, NOW, "dev", None, enr)
    assert "Disposition (Non Open Market) — not an open-market trade" in md
    assert "Automatic Sell — planned (10b5-1)" in md


def test_exit_rule_text_uses_the_market():
    from app.config import set_overrides
    from app.export import exit_rule_text

    set_overrides({"crypto_overrides.plan.exit_mode": "trail_ema20"})
    assert "at most 40 bars" in exit_rule_text("trail_ema20", "long", "crypto")
