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
    newsfeed.NAMES.clear()
    newsfeed.TOKEN.clear()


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


@responses.activate
def test_google_titles_lose_publisher_suffix_and_merge_with_yahoo():
    responses.add(responses.GET, re.compile(r"https://news\.google\.com/.*"), body=(FIX / "google_rss_dated.xml").read_text())
    items = newsfeed.google_news("ABSI", "stocks", datetime(2026, 11, 1, tzinfo=UTC))
    assert items and not any(i["title"].endswith(" - " + i["source"]) for i in items)
    yahoo_copy = {**items[0], "source": "Yahoo Finance"}
    out = newsfeed.check_news("ABSI", "stocks", 168, now=datetime(2026, 11, 20, tzinfo=UTC), name="Absci Corporation",
                              adapters=[("Yahoo", "news", lambda *a: [yahoo_copy], True),
                                        ("Google", "news", lambda *a: [items[0]], False)])
    assert len([i for i in out["items"] if i["title"] == items[0]["title"]]) <= 1


def test_three_letter_tickers_and_names():
    assert newsfeed.relevant(item("AMD stock jumps on AI deal"), "AMD", "Advanced Micro Devices")
    assert newsfeed.relevant(item("XRP price rallies 10%"), "XRP", None)
    assert newsfeed.relevant(item("Chipmaker (AMD) slides"), "AMD", None)
    assert not newsfeed.relevant(item("Turn ON the lights"), "ON", None)
    assert not newsfeed.relevant(item("ALL eyes on the Fed"), "ALL", None)
    assert newsfeed.short_name("The Allstate Corporation") == "Allstate"


def test_failed_checks_are_not_cached_and_name_is_cached():
    lookups = []

    def broken(*a):
        raise RuntimeError("down")

    def fake_lookup(symbol, market):
        lookups.append(symbol)
        return "Apple Inc."

    import app.providers.newsfeed as nf

    orig = nf.lookup_name
    nf.lookup_name = fake_lookup
    try:
        out = nf.check_news("AAPL", "stocks", 24, now=NOW, adapters=[("B", "news", broken, False)])
        assert out["cached"] is False
        again = nf.check_news("AAPL", "stocks", 24, now=NOW, adapters=[("B", "news", broken, False)])
        assert again["cached"] is False  # every source failed -> not served from cache
        nf.check_news("AAPL", "stocks", 48, now=NOW, adapters=[("G", "news", lambda *a: [], False)])
        assert lookups == ["AAPL"]  # company name looked up once per symbol
    finally:
        nf.lookup_name = orig


@responses.activate
def test_reddit_token_cached(monkeypatch):
    from app.config import set_overrides

    set_overrides({"reddit.client_id": "id", "reddit.client_secret": "sec"})
    responses.add(responses.POST, "https://www.reddit.com/api/v1/access_token", json={"access_token": "tok", "expires_in": 3600})
    responses.add(responses.GET, re.compile(r"https://oauth\.reddit\.com/search.*"), body=(NEWS / "reddit.json").read_text())
    newsfeed.reddit_posts("NVDA", "stocks", NOW - timedelta(days=7))
    newsfeed.reddit_posts("NVDA", "stocks", NOW - timedelta(days=7))
    assert sum(1 for c in responses.calls if "access_token" in c.request.url) == 1
    set_overrides({})


@responses.activate
def test_google_and_reddit_windows_follow_hours():
    responses.add(responses.GET, re.compile(r"https://news\.google\.com/.*"), body=(FIX / "google_rss_dated.xml").read_text())
    responses.add(responses.GET, re.compile(r"https://www\.reddit\.com/.*"), body=(NEWS / "reddit.json").read_text())
    since = datetime.now(UTC) - timedelta(hours=24) - timedelta(seconds=5)   # a few seconds pass before the call
    newsfeed.google_news("ABSI", "stocks", since)
    newsfeed.reddit_posts("NVDA", "stocks", since)
    assert "when%3A1d" in responses.calls[0].request.url
    assert "t=day" in responses.calls[1].request.url


@responses.activate
def test_short_ticker_reddit_searches_finance_subreddits_without_bare_ticker_and_hn_skips():
    responses.add(responses.GET, re.compile(r"https://www\.reddit\.com/.*"), body=(NEWS / "reddit.json").read_text())
    newsfeed.reddit_posts("ON", "stocks", NOW - timedelta(days=7))
    url = responses.calls[0].request.url
    assert "/r/stocks+" in url and "restrict_sr=1" in url and "%22ON%22+OR" not in url and "%24ON" in url
    assert newsfeed.hn_posts("ON", "stocks", NOW - timedelta(days=7)) == []   # no request: "ON" alone is noise
    assert len(responses.calls) == 1


def test_company_name_match_is_case_sensitive():
    assert not newsfeed.relevant(item("Analyst raises price target on Foo"), "TGT", "Target Corporation")
    assert newsfeed.relevant(item("Target beats on holiday sales"), "TGT", "Target Corporation")


@responses.activate
def test_finviz_layout_change_is_unavailable():
    responses.add(responses.GET, re.compile(r"https://finviz\.com/.*"), body='<table id="news-table"><tr><td>new markup</td></tr></table>')
    with pytest.raises(ValueError):
        newsfeed.finviz_news("AAPL", "stocks", NOW - timedelta(days=7))
    assert base.STATUS["news_finviz"].ok is False


def test_counts_before_merging_empty_titles_and_bad_links():
    a = [item("Apple beats estimates"), {**item(""), "url": "https://st/1"}, {**item(""), "url": "https://st/2"},
         {**item("Apple bad link"), "url": "javascript:alert(1)"}]
    b = [item("Apple beats estimates", source="Other")]
    out = newsfeed.check_news("AAPL", "stocks", 24, now=NOW, name="Apple Inc.",
                              adapters=[("A", "news", lambda *x: a, True), ("B", "news", lambda *x: b, True)])
    st = {s["name"]: s["count"] for s in out["sources"]}
    assert st == {"A": 3, "B": 1}                              # B found 1 (a duplicate of A's) — not 0
    assert len([i for i in out["items"] if i["title"] == ""]) == 2    # two image-only posts stay two
    assert not any(i["url"].startswith("javascript") for i in out["items"])


def test_relative_links_are_resolved():
    it = newsfeed._item("news", "Finviz", "x", "/news/123/abc", NOW, base_url="https://finviz.com/")
    assert it["url"] == "https://finviz.com/news/123/abc"


def test_name_matches_common_casings_but_not_a_lowercase_word():
    assert newsfeed.relevant(item("Nvidia stock jumps after earnings"), "NVDA", "NVIDIA Corporation")
    assert newsfeed.relevant(item("APPLE SHARES SURGE"), "AAPL", "Apple Inc.")
    assert newsfeed.relevant(item("bitcoin hits new high"), "BTC", "Bitcoin", market="crypto")   # coins: any case
    assert not newsfeed.relevant(item("Analyst raises price target on Foo"), "TGT", "Target Corporation")


@responses.activate
def test_crypto_tickers_keep_the_normal_reddit_search():
    responses.add(responses.GET, re.compile(r"https://www\.reddit\.com/.*"), body=(NEWS / "reddit.json").read_text())
    newsfeed.reddit_posts("BTC", "crypto", NOW - timedelta(days=7))
    url = responses.calls[0].request.url
    assert url.startswith("https://www.reddit.com/search.json") and "%22BTC%22" in url
