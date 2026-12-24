"""The price right now: where it comes from, how old it may be, and what happens when a source is silent or wrong."""
from datetime import UTC, date, datetime, timedelta

import pytest

from app.engine.trial import feed as trial_feed
from app.providers import http, live

NOW = datetime(2026, 12, 23, 18, 0, tzinfo=UTC)               # 13:00 in New York


class Reply:
    def __init__(self, body):
        self.body = body

    def json(self):
        return self.body


def meta(price, at, **more):
    return {"chart": {"result": [{"meta": {"regularMarketPrice": price, "regularMarketTime": at.timestamp(), **more}}]}}


@pytest.fixture
def web(monkeypatch):
    """`answers`: part of the address → body, or an exception; `asked`: every address requested."""
    answers, asked = {}, []

    def get(url, **kw):
        asked.append(url)
        body = next((b for part, b in answers.items() if part in url or part == (kw.get("params") or {}).get("interval")), None)
        if body is None or isinstance(body, Exception):
            raise body or ConnectionError(url)
        return Reply(body)
    monkeypatch.setattr(http, "get", get)
    live._cache.clear()
    yield answers, asked
    live._cache.clear()


def test_a_price_is_asked_once_a_minute_and_a_silent_symbol_is_left_out(web):
    answers, asked = web
    answers["/SPY"] = meta(690.5, NOW)
    keys = [("stocks", "SPY"), ("stocks", "GONE")]
    assert live.last_prices(keys) == {("stocks", "SPY"): {"price": 690.5, "at": NOW.isoformat()}}
    live.last_prices(keys)
    assert sum("/SPY" in u for u in asked) == 1 and sum("/GONE" in u for u in asked) == 2      # a failure isn't remembered


@pytest.mark.parametrize(("market", "symbol", "name"), [("stocks", "BRK.B", "/BRK-B"), ("europe", "CSPX", "/CSPX.L"), ("crypto", "BTC", "symbol")])
def test_each_market_has_its_own_names(web, market, symbol, name):
    answers, asked = web
    answers["ticker/price"], answers[name] = {"price": "90000"}, meta(1.0, NOW)
    assert (market, symbol) in live.last_prices([(market, symbol)])
    assert ("ticker/price" if market == "crypto" else name) in asked[0]


def test_a_coin_binance_does_not_answer_for_comes_from_yahoo(web):
    web[0]["/BTC-USD"] = meta(91000, NOW)
    assert live.last_prices([("crypto", "BTC")])[("crypto", "BTC")]["price"] == 91000


@pytest.mark.parametrize("price", [0, -1, float("nan")])
def test_a_price_that_cannot_be_is_no_price(web, price):
    web[0]["/SPY"] = meta(price, NOW)
    assert live.last_prices([("stocks", "SPY")]) == {}
    with pytest.raises(trial_feed.NoPrice):
        trial_feed.LiveFeed().quote("SPY", NOW)


def test_the_trial_never_trades_on_an_old_price(web):
    web[0]["/QQQ"] = meta(620, NOW - timedelta(minutes=4), previousClose=615)
    with pytest.raises(trial_feed.NoPrice, match="17:56"):
        trial_feed.LiveFeed().quote("QQQ", NOW)
    q = trial_feed.LiveFeed().quote("QQQ", NOW, max_age=300)
    assert (q.price, q.before) == (620, 615)


def test_a_coin_without_a_live_price_stops_the_decision(web):
    with pytest.raises(trial_feed.NoPrice):
        trial_feed.LiveFeed().quote("ETH", NOW)


def bars(times, closes, **events):
    n = len(times)
    q = {"open": closes, "high": closes, "low": closes, "close": closes, "volume": [1] * n}
    return {"chart": {"result": [{"timestamp": [int(t.timestamp()) for t in times], "indicators": {"quote": [q]}, **events}]}}


def test_the_official_close_and_the_half_hour_when_the_daily_bar_has_a_hole(web):
    days = [datetime(2026, 12, d, 14, 30, tzinfo=UTC) for d in (21, 22, 23)]
    web[0]["1d"] = bars(days, [600.0, None, 610.0])
    web[0]["30m"] = bars([datetime(2026, 12, 22, h, 30, tzinfo=UTC) for h in (19, 20)], [604.0, 605.0])
    f = trial_feed.LiveFeed()
    assert f.close("SPY", date(2026, 12, 21)) == 600 and f.close("SPY", date(2026, 12, 22)) == 605
    with pytest.raises(trial_feed.NoPrice):
        f.close("SPY", date(2026, 12, 24))


def test_a_dividend_is_found_by_its_day(web):
    ex = datetime(2026, 12, 18, 14, 30, tzinfo=UTC)
    web[0]["1d"] = bars([ex], [600.0], events={"dividends": {"x": {"amount": 1.9, "date": ex.timestamp()}}})
    f = trial_feed.LiveFeed()
    assert f.dividend("SPY", ex.date()) == 1.9 and f.dividend("SPY", date(2026, 12, 17)) == 0


def test_too_few_past_sessions_mean_no_decision(web):
    web[0]["30m"] = bars([datetime(2026, 12, 22, 14, 30, tzinfo=UTC)], [600.0])
    with pytest.raises(trial_feed.NoPrice, match="only 1 past"):
        trial_feed.LiveFeed().past("QQQ", date(2026, 12, 23))
