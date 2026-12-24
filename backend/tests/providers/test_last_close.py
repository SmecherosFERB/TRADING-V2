"""After midnight UTC Yahoo blanks the close of the day that just ended; its header still has it."""
from datetime import UTC, datetime

import pytest

from app.providers import stocks


def payload(day_of_quote="2026-12-23T21:00", close=None):
    at = lambda x: int(datetime.fromisoformat(x).replace(tzinfo=UTC).timestamp())  # noqa: E731
    return {"chart": {"result": [{
        "meta": {"gmtoffset": -18000, "regularMarketPrice": 734.44, "regularMarketTime": at(day_of_quote)},
        "timestamp": [at("2026-12-22T14:30"), at("2026-12-23T14:30")],
        "indicators": {"quote": [{"open": [728.9, 728.5], "high": [731.0, 734.8], "low": [727.0, 726.9], "close": [728.7, close], "volume": [4e7, 3e7]}],
                       "adjclose": [{"adjclose": [728.7, close]}]}}]}}


class Reply:
    def __init__(self, p):
        self.p = p

    def json(self):
        return self.p


@pytest.fixture
def fetch(monkeypatch):
    asked = []

    def get(p):
        monkeypatch.setattr(stocks.http, "get", lambda url, params=None, **kw: asked.append(params) or Reply(p))
        return stocks.fetch_yahoo_chart("SPY", datetime(2026, 12, 1).date()), asked
    return get


def test_the_blank_close_comes_from_the_header_without_another_download(fetch):
    d, asked = fetch(payload())
    assert d.index[-1].date().isoformat() == "2026-12-23"
    assert d.iloc[-1].to_dict() == {"open": 728.5, "high": 734.8, "low": 726.9, "close": 734.44, "volume": 3e7}
    assert len(asked) == 1


def test_a_header_from_another_day_is_not_used(fetch):
    d, _ = fetch(payload(day_of_quote="2026-12-22T21:00"))
    assert d.index[-1].date().isoformat() == "2026-12-22"
