from datetime import date

from app.config import set_overrides
from app.engine.context import build_context, sentiment_points, tag_headline, trading_days_until
from app.models import Candidate

D = date(2026, 12, 4)  # Friday


def cand(market="stocks"):
    return Candidate("X", market, "vcp", D, "buy_stop", 100, 95, 2, 0.8, {}, 5e7)


def news(title, published="2026-12-03T10:00:00+00:00"):
    return [{"title": title, "link": "https://e/x", "source": "Yahoo Finance", "published": published}]


def test_tag_headline():
    assert "dilution" in tag_headline("Company announces $500M share offering", "stocks")
    assert "earnings" in tag_headline("Shares rise on strong quarterly results", "stocks")
    assert "hack" in tag_headline("Exchange hacked, funds drained", "crypto")
    assert "hack" not in tag_headline("Hackathon winners announced", "crypto")


def test_trading_days_until_skips_weekend():
    assert trading_days_until(D, date(2026, 12, 9), "stocks") == 3
    assert trading_days_until(D, date(2026, 12, 9), "crypto") == 5
    assert trading_days_until(D, date(2026, 12, 3), "stocks") <= 0


def test_earnings_veto_window():
    ctx, vetoes, _ = build_context(cand(), date(2026, 12, 9), [], None, None, 0, [])
    assert vetoes and vetoes[0].startswith("Earnings on Dec 9") and "3 trading days" in vetoes[0]
    assert ctx["earnings_in_days"] == 3 and ctx["vetoed"] is True
    assert build_context(cand(), date(2026, 12, 14), [], None, None, 0, [])[1] == []  # 6 days
    assert build_context(cand(), date(2026, 12, 3), [], None, None, 0, [])[1] == []   # past
    assert build_context(cand(), None, [], None, None, 0, [])[1] == []


def test_news_veto_quotes_headline():
    title = "Company says no plans for a share offering"
    ctx, vetoes, _ = build_context(cand(), None, news(title), None, None, 0, [])
    assert any(title in v for v in vetoes)
    assert "dilution" in ctx["news"][0]["tags"]


def test_crypto_does_not_veto_dilution():
    assert build_context(cand("crypto"), None, news("Token unlock dilution fears"), None, None, 0, [])[1] == []
    assert build_context(cand("crypto"), None, news("X protocol exploited, $50M drained"), None, None, 0, [])[1]


def test_veto_toggle_disables():
    set_overrides({"news.veto_enabled.dilution": False})
    assert build_context(cand(), None, news("Company prices share offering"), None, None, 0, [])[1] == []


def test_sentiment_points():
    s = {"bullish": 18, "bearish": 2, "tagged": 20, "messages": 30, "msgs_per_hour": 35.0}
    assert sentiment_points(s, 10.0, 6) == (-10, True, "crowded")
    assert sentiment_points(s, 10.0, 3)[1] is False
    bear = {"bullish": 6, "bearish": 14, "tagged": 20, "messages": 30, "msgs_per_hour": 5.0}
    assert sentiment_points(bear, 10.0, 6) == (-5, False, "bearish")
    few = {"bullish": 6, "bearish": 2, "tagged": 8, "messages": 30, "msgs_per_hour": 5.0}
    assert sentiment_points(few, 10.0, 6) == (0, False, "too few messages")
    assert sentiment_points(None, None, 0) == (0, False, "unavailable")


def test_context_shape_and_unavailable():
    s = {"bullish": 12, "bearish": 8, "tagged": 20, "messages": 30, "msgs_per_hour": 4.0}
    ctx, vetoes, pts = build_context(cand(), None, None, s, 5.0, 6, ["news"])
    assert set(ctx) == {"earnings_date", "earnings_in_days", "news", "sentiment", "vetoed", "unavailable", "events", "filings", "shelf"}
    assert ctx["unavailable"] == ["news"] and ctx["news"] == [] and pts == 0
    assert ctx["sentiment"]["bullish_pct"] == 0.6 and ctx["sentiment"]["label"] == "neutral"


def test_earnings_on_signal_day_is_vetoed():
    ctx, vetoes, _ = build_context(cand(), D, [], None, None, 0, [])
    assert vetoes and vetoes[0] == "Earnings on Dec 4 (today)"
    assert ctx["earnings_in_days"] == 0


def test_narrowed_keywords():
    assert "dilution" not in tag_headline("Apple expands cloud offering", "stocks")
    assert "dilution" not in tag_headline("Company completes public offering of senior notes", "stocks")
    assert "dilution" in tag_headline("Company announces secondary offering of common stock", "stocks")
    assert "investigation" not in tag_headline("Microsoft faces lawsuit over AI", "stocks")
    assert "legal" in tag_headline("Microsoft faces lawsuit over AI", "stocks")
    assert "hack" not in tag_headline("Traders exploit volatility in BTC", "crypto")


def test_crypto_veto_requires_symbol_in_headline():
    c = Candidate("BTC", "crypto", "vcp", D, "buy_stop", 100, 95, 2, 0.8, {}, 5e7)
    assert build_context(c, None, news("Bybit hacked, $1.5B drained"), None, None, 0, [])[1] == []
    assert build_context(c, None, news("BTC bridge exploited, funds drained"), None, None, 0, [])[1]


def test_dilution_lookback_30_days_other_tags_7():
    old = "2026-11-14T10:00:00+00:00"  # 20 days before the Dec 4 signal
    _, v1, _ = build_context(cand(), None, news("Company files shelf registration for $200M", old), None, None, 0, [])
    assert v1 and "dilution" in v1[0]
    _, v2, _ = build_context(cand(), None, news("SEC investigation into accounting", old), None, None, 0, [])
    assert v2 == []



def ev(day, block=True, kind="clinical", note="Phase 1 readout", symbol="X"):
    return {"id": 1, "market": "stocks", "symbol": symbol, "day": day.isoformat(), "kind": kind, "note": note,
            "block": block}


def test_event_veto_window_includes_signal_day():
    for day, n in ((D, "today"), (date(2026, 12, 11), "in 5 trading days")):
        _, vetoes, _ = build_context(cand(), None, [], None, None, 0, [], events=[ev(day)])
        assert vetoes == [f"Event: clinical — Phase 1 readout on {day.strftime('%b')} {day.day} ({n})"]


def test_event_outside_window_or_not_blocking_is_not_a_veto():
    for e in (ev(date(2026, 12, 3)), ev(date(2026, 12, 14)), ev(date(2026, 12, 8), block=False)):
        ctx, vetoes, _ = build_context(cand(), None, [], None, None, 0, [], events=[e])
        assert vetoes == []
    ctx, _, _ = build_context(cand(), None, [], None, None, 0, [],
                              events=[ev(date(2026, 12, 3)), ev(date(2026, 12, 14)), ev(date(2027, 3, 1))])
    assert [e["day"] for e in ctx["events"]] == ["2026-12-14"]  # past and > 60 days hidden


def test_event_veto_can_be_disabled():
    set_overrides({"news.veto_enabled.event": False})
    _, vetoes, _ = build_context(cand(), None, [], None, None, 0, [], events=[ev(D)])
    assert vetoes == []



def test_anti_dilution_is_not_a_dilution_tag():
    assert "dilution" not in tag_headline("Rail Vision eliminates toxic warrants with anti-dilution provisions", "stocks")
    assert "dilution" not in tag_headline("Warrants with antidilution protection removed", "stocks")
    assert "dilution" in tag_headline("Company warns of dilution from new warrants", "stocks")



def test_event_on_non_trading_day_after_signal_is_labelled_next_session():
    sat = date(2026, 12, 5)  # D is Friday
    _, vetoes, _ = build_context(cand(), None, [], None, None, 0, [], events=[ev(sat)])
    assert vetoes == ["Event: clinical — Phase 1 readout on Dec 5 (before the next session)"]


def test_news_look_back_rejects_headlines_from_after_the_next_day():
    for published, vetoed in (("2026-12-05T01:00:00+00:00", True), ("2026-12-07T10:00:00+00:00", False)):
        _, vetoes, _ = build_context(cand(), None, news("Company prices $500M share offering", published),
                                     None, None, 0, [])
        assert bool(vetoes) is vetoed, published



def fl(form, day):
    return {"form": form, "filed": day.isoformat(), "period": None}


def test_424b5_within_30_days_vetoes():
    _, vetoes, _ = build_context(cand(), None, [], None, None, 0, [], filings=[fl("424B5", date(2026, 11, 24))])
    assert vetoes == ["Filing: 424B5 (share offering) filed Nov 24"]


def test_424b2_ignored():
    ctx, vetoes, _ = build_context(cand(), None, [], None, None, 0, [], filings=[fl("424B2", date(2026, 11, 24))])
    assert vetoes == [] and ctx["shelf"] == []


def test_frequent_filer_no_veto_no_424b3_warning():
    fs = ([fl("424B2", date(2026, 11, d)) for d in (2, 5, 9, 12, 16)] + [fl("424B3", date(2026, 11, 18)),
          fl("424B5", date(2026, 11, 20))])
    ctx, vetoes, _ = build_context(cand(), None, [], None, None, 0, [], filings=fs)
    assert vetoes == [] and ctx["shelf"] == []


def test_resale_supplements_do_not_hide_a_share_offering():
    fs = [fl("424B3", date(2026, 11, d)) for d in (2, 5, 9, 12, 16)] + [fl("424B5", date(2026, 11, 20))]
    _, vetoes, _ = build_context(cand(), None, [], None, None, 0, [], filings=fs)
    assert vetoes == ["Filing: 424B5 (share offering) filed Nov 20"]


def test_frequent_filer_still_gets_s3_warning():
    fs = [fl("424B2", date(2026, 11, d)) for d in (2, 5, 9, 12, 16)] + [fl("S-3ASR", date(2026, 11, 10))]
    ctx, _, _ = build_context(cand(), None, [], None, None, 0, [], filings=fs)
    assert [f["form"] for f in ctx["shelf"]] == ["S-3ASR"]


def test_shelf_only_warns():
    ctx, vetoes, _ = build_context(cand(), None, [], None, None, 0, [], filings=[fl("S-3ASR", date(2026, 11, 14))])
    assert vetoes == [] and ctx["shelf"][0]["form"] == "S-3ASR"
    assert ctx["filings"][0]["form"] == "S-3ASR"


def test_filings_loaded_skip_keyword_dilution():
    ctx, vetoes, _ = build_context(cand(), None, news("Company prices $500M share offering"), None, None, 0, [],
                                   filings=[])
    assert vetoes == []


def test_filings_unavailable_keep_keyword_veto():
    _, vetoes, _ = build_context(cand(), None, news("Company prices $500M share offering"), None, None, 0,
                                 ["filings"], filings=None)
    assert vetoes and vetoes[0].startswith("News: dilution")


def test_filing_window_bounds():
    for day, vetoed in ((date(2026, 12, 5), True), (date(2026, 12, 7), False), (date(2026, 11, 3), False)):
        _, vetoes, _ = build_context(cand(), None, [], None, None, 0, [], filings=[fl("424B5", day)])
        assert bool(vetoes) is vetoed, day


def test_filing_veto_can_be_disabled():
    set_overrides({"news.veto_enabled.filing": False})
    _, vetoes, _ = build_context(cand(), None, [], None, None, 0, [], filings=[fl("424B5", D)])
    assert vetoes == []



def test_partial_filing_list_keeps_keyword_dilution_veto():
    fs = [fl("4", date(2026, 12, 3))] * 100  # 100 rows, all from one day: the 30-day window is not covered
    _, vetoes, _ = build_context(cand(), None, news("Company prices $500M share offering"), None, None, 0, [],
                                 filings=fs)
    assert vetoes and vetoes[0].startswith("News: dilution")



def test_bearish_news_does_not_veto_shorts():
    from dataclasses import replace

    short = replace(cand(), direction="short")
    _, vetoes, _ = build_context(short, None, news("Company prices $500M share offering"), None, None, 0, [])
    assert vetoes == []
    _, vetoes, _ = build_context(short, D, [], None, None, 0, [])
    assert vetoes and vetoes[0].startswith("Earnings")


def test_share_offering_does_not_veto_a_short():
    from dataclasses import replace

    short = replace(cand(), direction="short")
    ctx, vetoes, _ = build_context(short, None, [], None, None, 0, [], filings=[fl("424B5", D)])
    assert vetoes == [] and ctx["filings"]                       # still listed, just not blocking


def test_frequent_filer_keeps_s3_shelf_warning():
    filings = [fl("424B2", date(2026, 11, 20 + i)) for i in range(4)] + [fl("S-3", D), fl("424B3", D)]
    ctx, _, _ = build_context(cand(), None, [], None, None, 0, [], filings=filings)
    assert [f["form"] for f in ctx["shelf"]] == ["S-3"]
