import json
import re
from pathlib import Path

import pytest
import responses

from app.providers import base, stocks

FIX = Path(__file__).parent.parent / "fixtures"


@pytest.fixture(autouse=True)
def _no_sleep(monkeypatch):
    monkeypatch.setattr("app.providers.http.time.sleep", lambda s: None)
    base.STATUS.clear()


def test_parse_yahoo_chart_adjusts_and_drops_nulls():
    payload = json.loads((FIX / "yahoo_aapl_1mo.json").read_text())
    res = payload["chart"]["result"][0]
    res["indicators"]["quote"][0]["close"][0] = None
    df = stocks.parse_yahoo_chart(payload)
    assert list(df.columns) == ["open", "high", "low", "close", "volume"]
    assert df.index.is_monotonic_increasing and df.index.is_unique
    assert df.index.name == "date"
    assert len(df) == len(res["timestamp"]) - 1
    assert df["close"].iloc[-1] == pytest.approx(res["indicators"]["adjclose"][0]["adjclose"][-1])
    assert (df["high"] >= df["low"]).all()


def test_yahoo_symbol_mapping():
    assert stocks.yahoo_symbol("BRK.B") == "BRK-B"
    assert stocks.stooq_symbol("BRK.B") == "brk-b.us"


@responses.activate
def test_stock_falls_back_to_stooq_when_yahoo_500():
    responses.add(responses.GET, re.compile(r"https://query1\.finance\.yahoo\.com/.*"), status=500)
    responses.add(
        responses.GET,
        re.compile(r"https://stooq\.com/q/d/l/.*"),
        body=(FIX / "stooq_aapl.csv").read_text(),
    )
    df, source = stocks.fetch_stock_daily("AAPL")
    assert source == "stooq"
    assert len(df) == 4
    assert df["close"].iloc[-1] == 351.0
    assert base.STATUS["yahoo"].ok is False


@responses.activate
def test_stock_uses_yahoo_when_up():
    responses.add(
        responses.GET,
        re.compile(r"https://query1\.finance\.yahoo\.com/.*"),
        body=(FIX / "yahoo_aapl_1mo.json").read_text(),
    )
    df, source = stocks.fetch_stock_daily("AAPL")
    assert source == "yahoo"
    assert len(df) > 10


@responses.activate
def test_yahoo_retries_once_then_hands_over_to_stooq(monkeypatch):
    import re as _re
    from datetime import date as _date

    from app.providers import http as _http
    from app.providers import stocks as _stocks

    monkeypatch.setattr(_http.time, "sleep", lambda s: None)
    responses.add(responses.GET, _re.compile(r"https://query1\.finance\.yahoo\.com/.*"), status=429)
    responses.add(responses.GET, _re.compile(r"https://query1\.finance\.yahoo\.com/.*"), status=429)
    responses.add(responses.GET, _re.compile(r"https://query1\.finance\.yahoo\.com/.*"), status=429)
    responses.add(responses.GET, _re.compile(r"https://stooq\.com/.*"),
                  body="Date,Open,High,Low,Close,Volume\n2026-12-01,1,2,0.5,1.5,100\n")
    _, source = _stocks.fetch_stock_daily("AAPL", _date(2026, 11, 1))
    yahoo_calls = [c for c in responses.calls if "yahoo" in c.request.url]
    assert source == "stooq" and len(yahoo_calls) == 2


def test_a_day_yahoo_forgot_is_rebuilt_from_half_hours(monkeypatch):
    from datetime import datetime, timedelta

    from app.providers import stocks
    ny = datetime.now(stocks.ZoneInfo("America/New_York")).replace(hour=9, minute=30, second=0, microsecond=0)
    stamp = lambda back: int((ny - timedelta(days=back)).timestamp())  # noqa: E731
    offset = int(ny.utcoffset().total_seconds())
    bar = lambda c: {k: c for k in ("open", "high", "low", "close", "volume")}  # noqa: E731
    daily = {"chart": {"result": [{"timestamp": [stamp(3), stamp(2), stamp(1)], "meta": {"gmtoffset": offset},
                                   "indicators": {"quote": [bar([100.0, 110.0, None])], "adjclose": [{"adjclose": [50.0, 55.0, None]}]}}]}}
    half = {"chart": {"result": [{"timestamp": [stamp(1) + 1800 * i for i in range(13)], "meta": {"gmtoffset": offset},
                                  "indicators": {"quote": [bar([float(120 + i) for i in range(13)])]}}]}}

    class R:
        def __init__(self, p):
            self.p = p

        def json(self):
            return self.p

    monkeypatch.setattr(stocks.http, "get", lambda url, params, **kw: R(half if params["interval"] == "30m" else daily))
    df = stocks.fetch_yahoo_chart("SPY", ny.date() - timedelta(days=5))
    assert df["close"].tolist() == [50.0, 55.0, 66.0] and df["open"].iloc[-1] == 60.0                 # 132 and 120, adjusted by half
    monkeypatch.setattr(stocks.http, "get", lambda url, params, **kw: R(daily) if params["interval"] == "1d" else 1 / 0)
    assert len(stocks.fetch_yahoo_chart("SPY", ny.date() - timedelta(days=5))) == 2                    # still usable without it
