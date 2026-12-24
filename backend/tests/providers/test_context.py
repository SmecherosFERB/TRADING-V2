import json
import re
from datetime import UTC, date, datetime, timedelta
from email.utils import parsedate_to_datetime
from pathlib import Path

import pytest
import requests
import responses

from app.providers import base, context

FIX = Path(__file__).parent.parent / "fixtures"


@pytest.fixture(autouse=True)
def _no_sleep(monkeypatch):
    monkeypatch.setattr("app.providers.http.time.sleep", lambda s: None)
    base.STATUS.clear()


def _newest_yahoo():
    s = (FIX / "yahoo_rss_nvda.xml").read_text()
    return max(parsedate_to_datetime(d) for d in re.findall(r"<pubDate>(.*?)</pubDate>", s))


@responses.activate
def test_earnings_from_tradingview():
    responses.add(responses.POST, "https://scanner.tradingview.com/america/scan",
                  body=(FIX / "tv_earnings.json").read_text())
    out = context.fetch_earnings_dates(["NVDA", "AAPL"], date(2026, 12, 2))
    assert isinstance(out["NVDA"], date) and out["NVDA"].year == 2027
    assert "AAPL" in out


@responses.activate
def test_earnings_fallback_nasdaq():
    responses.add(responses.POST, "https://scanner.tradingview.com/america/scan", status=500)
    responses.add(responses.GET, re.compile(r"https://api\.nasdaq\.com/api/calendar/earnings.*"),
                  body=(FIX / "nasdaq_earnings.json").read_text())
    out = context.fetch_earnings_dates(["RY", "ZZZZ"], date(2026, 12, 2))
    assert "RY" in out and "ZZZZ" not in out


@responses.activate
def test_news_yahoo_parses_and_filters_lookback():
    responses.add(responses.GET, re.compile(r"https://feeds\.finance\.yahoo\.com/.*"),
                  body=(FIX / "yahoo_rss_nvda.xml").read_text())
    now = _newest_yahoo() + timedelta(days=1)
    items = context.fetch_news("NVDA", "stocks", now, 7)
    assert items and all(set(i) == {"title", "link", "source", "published"} for i in items)
    assert all(datetime.fromisoformat(i["published"]) >= now - timedelta(days=7) for i in items)
    pubs = [i["published"] for i in items]
    assert pubs == sorted(pubs, reverse=True) and len(items) <= 20


@responses.activate
def test_news_falls_back_to_google():
    responses.add(responses.GET, re.compile(r"https://feeds\.finance\.yahoo\.com/.*"), status=500)
    responses.add(responses.GET, re.compile(r"https://news\.google\.com/.*"),
                  body=(FIX / "google_rss_nvda.xml").read_text())
    items = context.fetch_news("NVDA", "stocks", datetime.now(UTC), 3650)
    assert items and items[0]["source"]
    assert base.STATUS["yahoo_news"].ok is False


@responses.activate
def test_news_empty_feed_is_empty_list():
    responses.add(responses.GET, re.compile(r"https://feeds\.finance\.yahoo\.com/.*"),
                  body='<?xml version="1.0"?><rss version="2.0"><channel><title>x</title></channel></rss>')
    assert context.fetch_news("NVDA", "stocks", datetime.now(UTC), 7) == []


@responses.activate
def test_sentiment_counts():
    responses.add(responses.GET, re.compile(r"https://api\.stocktwits\.com/.*NVDA\.json"),
                  body=(FIX / "stocktwits_nvda.json").read_text())
    s = context.fetch_sentiment("NVDA", "stocks")
    assert s["tagged"] == s["bullish"] + s["bearish"]
    assert s["messages"] == 30 and s["msgs_per_hour"] > 0


@responses.activate
def test_sentiment_crypto_uses_dot_x():
    responses.add(responses.GET, re.compile(r"https://api\.stocktwits\.com/.*"),
                  body=(FIX / "stocktwits_btc.json").read_text())
    context.fetch_sentiment("BTC", "crypto")
    assert responses.calls[0].request.url.endswith("/BTC.X.json")


@responses.activate
def test_sentiment_404_raises():
    responses.add(responses.GET, re.compile(r"https://api\.stocktwits\.com/.*"), status=404,
                  body=json.dumps({"response": {"status": 404}}))
    with pytest.raises(requests.HTTPError):
        context.fetch_sentiment("NOPE", "stocks")


@responses.activate
def test_sentiment_rate_not_capped_by_one_hour_floor():
    now = datetime(2026, 12, 2, 12, 0, tzinfo=UTC)
    msgs = [{"id": i, "created_at": (now - timedelta(seconds=12 * i)).strftime("%Y-%m-%dT%H:%M:%SZ"),
             "entities": {"sentiment": {"basic": "Bullish"}}} for i in range(30)]
    responses.add(responses.GET, re.compile(r"https://api\.stocktwits\.com/.*"), json={"messages": msgs})
    s = context.fetch_sentiment("MEME", "stocks")
    assert s["msgs_per_hour"] > 200  # 30 messages in ~6 minutes


@responses.activate
def test_news_between_uses_date_window():
    responses.add(responses.GET, re.compile(r"https://news\.google\.com/.*"),
                  body=(FIX / "google_rss_dated.xml").read_text())
    items = context.fetch_news_between("ABSI", "stocks", date(2026, 11, 15), date(2026, 11, 18))
    q = responses.calls[0].request.url
    assert "after%3A2026-11-15" in q and "before%3A2026-11-18" in q and "%22ABSI%22" in q
    assert 0 < len(items) <= 5


@responses.activate
def test_dilution_news_query():
    responses.add(responses.GET, re.compile(r"https://news\.google\.com/.*"),
                  body=(FIX / "google_rss_dated.xml").read_text())
    context.fetch_dilution_news("ABSI", datetime(2026, 12, 1, tzinfo=UTC))
    q = responses.calls[0].request.url
    assert "shelf" in q and "offering" in q and "when%3A30d" in q



def _rss(titles):
    items = "".join(f"<item><title>{t}</title><link>https://e/{i}</link><pubDate>Wed, 25 Nov 2026 10:00:00 GMT"
                    f"</pubDate><source>Src</source></item>" for i, t in enumerate(titles))
    return f'<?xml version="1.0"?><rss version="2.0"><channel>{items}</channel></rss>'


@responses.activate
def test_dilution_news_keeps_only_headlines_about_the_symbol():
    responses.add(responses.GET, re.compile(r"https://news\.google\.com/.*"), body=_rss([
        "Salesforce (CRM) Files Share Offering for Employee Plan",
        "Keurig Dr Pepper raises $2 billion stock offering",
        "Tracer Dilution Gauging guidance on rivers",
        "ON Semiconductor (NASDAQ:ON) prices $1.5 billion convertible notes offering",
        "onsemi stock offering? on second thought",
    ]))
    items = context.fetch_dilution_news("ON", datetime(2026, 12, 1, tzinfo=UTC))
    assert [i["title"] for i in items] == ["ON Semiconductor (NASDAQ:ON) prices $1.5 billion convertible notes offering"]
    assert "%22ON%22" in responses.calls[0].request.url  # symbol quoted


def test_mentions_ticker_edge_cases():
    m = context.mentions_ticker
    assert m("ON Semiconductor prices offering", "ON") and m("Shares of (NASDAQ: ON) fall", "ON")
    assert not m("E.ON and BMW expand V2G offering", "ON")
    assert not m("SEABOURN ANNOUNCES SALE OFFERING BENEFITS ON NEARLY ALL VOYAGES", "ALL")
    assert m("XYZ CORP (NYSE:ALL) ANNOUNCES PUBLIC OFFERING OF COMMON STOCK", "ALL")
    assert m("$ALL PRICES SECONDARY OFFERING", "ALL")


@pytest.mark.parametrize("symbol, title", [
    ("BRO", "Fresh Snowfall Turns J&K's Bhaderwah, Guldanda into Winter Wonderlands; BRO Clears Snowbound Roads - Republic World"),
    ("ROP", "ROP warns public as cyber fraud methods become more complex - Times of Oman"),
    ("ROP", "What Could Roche Holding (SWX:ROP) Gain From Its New MS Therapy Deal? - Simply Wall St"),
    ("ACM", "ACM Research (NasdaqGM:ACMR) Stock Forecast & Analyst Predictions - Simply Wall St"),
    ("ACM", "What AI Job Postings Ask For - Communications of the ACM"),
    ("VNT", "Ventia (ASX:VNT): ASX 100 Services Group Extends Its Defence Contract - Kalkine Media"),
    ("TW", "Agrivoltaics could generate 32.8 TW using 1% of global agricultural land - pv magazine Global"),
])
def test_a_headline_about_something_else_with_the_same_letters_does_not_count(symbol, title):
    assert not context.mentions_ticker(title, symbol)


@pytest.mark.parametrize("symbol, title", [
    ("ROP", "Is Roper Technologies (NASDAQ:ROP) Gaining Momentum From Raised Guidance and a Smaller Share Count? - kalkine.com"),
    ("DOCU", "DocuSign climbs 19% on Q3 beat and raised full-year outlook (DOCU:NASDAQ) - Seeking Alpha"),
    ("AXS", "AXS Downgraded by Wells Fargo to Equal-Weight, PT Cut to $106 - GuruFocus"),
    ("BBIO", "BBIO: Three launches, hypoparathyroidism data, and ATTRUBY acceleration define the next 18 months - TradingView"),
    ("VNT", "Vontier Corporation (VNT) Stock Price, News & Analysis - StockTitan"),
    ("DXC", "DXC prices $500 million notes offering"),
])
def test_a_headline_about_the_company_counts(symbol, title):
    assert context.mentions_ticker(title, symbol)
