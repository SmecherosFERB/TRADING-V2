import re
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
import responses

from app.providers import base, newsfeed

FIX = Path(__file__).parent.parent / "fixtures"
NEWS = FIX / "news"
NOW = datetime(2026, 12, 4, 10, 0, tzinfo=UTC)


@pytest.fixture(autouse=True)
def _clear():
    base.STATUS.clear()
    newsfeed.CACHE.clear()


@responses.activate
def test_nasdaq_adapter():
    responses.add(responses.GET, re.compile(r"https://www\.nasdaq\.com/feed/rssoutbound.*"), body=(NEWS / "nasdaq.xml").read_text())
    items = newsfeed.nasdaq_news("AAPL", "stocks", NOW - timedelta(days=30))
    assert items and all(i["platform"] == "news" and i["source"] for i in items)
    assert items[0]["url"].startswith("http") and items[0]["published"].endswith("+00:00")


@responses.activate
def test_finviz_adapter_dates():
    responses.add(responses.GET, re.compile(r"https://finviz\.com/quote\.ashx.*"), body=(NEWS / "finviz.html").read_text())
    items = newsfeed.finviz_news("AAPL", "stocks", datetime(2026, 11, 1, tzinfo=UTC))
    assert items[0]["title"].startswith("01 Quantum Says") and items[0]["source"] == "CryptoProwl"
    assert items[0]["published"] == "2026-12-04T04:58:00+00:00"  # Dec-03-26 11:58PM New York time
    assert items[1]["published"].startswith("2026-12-04T02:50")  # time-only row inherits the date


@responses.activate
def test_hn_and_reddit_adapters():
    responses.add(responses.GET, re.compile(r"https://hn\.algolia\.com/.*"), body=(NEWS / "hn.json").read_text())
    hn = newsfeed.hn_posts("NVDA", "stocks", datetime(2020, 1, 1, tzinfo=UTC))
    assert hn and hn[0]["platform"] == "hn" and hn[0]["url"]
    responses.add(responses.GET, re.compile(r"https://www\.reddit\.com/search\.json.*"), body=(NEWS / "reddit.json").read_text())
    rd = newsfeed.reddit_posts("NVDA", "stocks", NOW - timedelta(days=7))
    assert rd[0]["platform"] == "reddit" and rd[0]["source"] == "r/wallstreetbets"
    assert rd[0]["url"] == "https://www.reddit.com/r/wallstreetbets/comments/abc/nvda_earnings_play/"
    assert "IV is crazy" in rd[0]["text"]


@responses.activate
def test_stocktwits_adapter_has_text():
    responses.add(responses.GET, re.compile(r"https://api\.stocktwits\.com/.*"), body=(FIX / "stocktwits_nvda.json").read_text())
    items = newsfeed.stocktwits_posts("NVDA", "stocks", datetime(2020, 1, 1, tzinfo=UTC))
    assert items and items[0]["platform"] == "stocktwits" and items[0]["text"]


def item(title, source="X", platform="news", hours_ago=1, text=""):
    return {"platform": platform, "source": source, "title": title, "text": text, "url": "https://e/" + title[:5],
            "published": (NOW - timedelta(hours=hours_ago)).isoformat(), "author": None}


def test_aggregate_failures_relevance_dedupe_window_cache():
    calls = []

    def trusted(symbol, market, since):
        calls.append("trusted")
        return [item("Apple beats estimates"), item("Old story", hours_ago=100)]

    def search(symbol, market, since):
        return [item("Apple beats estimates", source="Other"), item("Bananas are cheap"), item("Why $AAPL is up", platform="reddit")]

    def broken(symbol, market, since):
        raise RuntimeError("timeout")

    adapters = [("Yahoo", "news", trusted, True), ("Google", "news", search, False), ("Broken", "news", broken, False)]
    out = newsfeed.check_news("AAPL", "stocks", 24, now=NOW, adapters=adapters, name="Apple Inc.")
    titles = [i["title"] for i in out["items"]]
    assert titles == ["Apple beats estimates", "Why $AAPL is up"]  # deduped, unrelated + old dropped
    assert out["items"][0]["also_in"] == ["Other"]
    st = {s["name"]: s for s in out["sources"]}
    assert st["Broken"]["status"] == "unavailable" and st["Yahoo"]["count"] == 1 and out["cached"] is False
    again = newsfeed.check_news("AAPL", "stocks", 24, now=NOW, adapters=adapters, name="Apple Inc.")
    assert again["cached"] is True and calls == ["trusted"]


def test_short_ticker_needs_cashtag_or_name():
    def search(symbol, market, since):
        return [item("Turn ON the lights"), item("$ON jumps after earnings"), item("ON Semiconductor raises outlook")]

    out = newsfeed.check_news("ON", "stocks", 24, now=NOW, adapters=[("G", "news", search, False)],
                              name="ON Semiconductor Corporation")
    assert [i["title"] for i in out["items"]] == ["$ON jumps after earnings", "ON Semiconductor raises outlook"]


def test_no_results_is_fine():
    out = newsfeed.check_news("ZZZZ", "stocks", 72, now=NOW, adapters=[("G", "news", lambda *a: [], False)], name=None)
    assert out["items"] == [] and out["sources"][0]["status"] == "ok"
