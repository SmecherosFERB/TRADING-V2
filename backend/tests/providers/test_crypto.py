import re
from datetime import date
from pathlib import Path

import pytest
import responses

from app.providers import base, crypto

FIX = Path(__file__).parent.parent / "fixtures"


@pytest.fixture(autouse=True)
def _no_sleep(monkeypatch):
    monkeypatch.setattr("app.providers.http.time.sleep", lambda s: None)
    base.STATUS.clear()


@responses.activate
def test_binance_mirror_fallback():
    responses.add(responses.GET, re.compile(r"https://api\.binance\.com/.*"), status=451)
    responses.add(
        responses.GET,
        re.compile(r"https://data-api\.binance\.vision/.*"),
        body=(FIX / "binance_btc_klines.json").read_text(),
    )
    df, source = crypto.fetch_crypto_daily("BTC", start=date(2026, 11, 1))
    assert source == "binance_mirror"
    assert len(df) == 30
    assert df.index.is_monotonic_increasing
    assert list(df.columns) == ["open", "high", "low", "close", "volume"]


@responses.activate
def test_binance_paginates():
    import json

    rows = json.loads((FIX / "binance_btc_klines.json").read_text())
    calls = {"n": 0}

    def cb(request):
        calls["n"] += 1
        # first page full (limit=1000 simulated by returning the limit via monkeypatch), second short
        return (200, {}, json.dumps(rows[:2] if calls["n"] == 1 else rows[2:3]))

    responses.add_callback(responses.GET, re.compile(r"https://api\.binance\.com/.*"), callback=cb)
    df, source = crypto.fetch_crypto_daily("BTC", start=date(2026, 11, 1), page_limit=2)
    assert source == "binance"
    assert calls["n"] == 2
    assert len(df) == 3


@responses.activate
def test_crypto_falls_back_to_yahoo():
    responses.add(responses.GET, re.compile(r"https://api\.binance\.com/.*"), status=451)
    responses.add(responses.GET, re.compile(r"https://data-api\.binance\.vision/.*"), status=500)
    responses.add(
        responses.GET,
        re.compile(r"https://query1\.finance\.yahoo\.com/.*BTC-USD.*"),
        body=(FIX / "yahoo_btc_1mo.json").read_text(),
    )
    df, source = crypto.fetch_crypto_daily("BTC")
    assert source == "yahoo"
    assert len(df) > 10
