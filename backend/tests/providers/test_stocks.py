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
