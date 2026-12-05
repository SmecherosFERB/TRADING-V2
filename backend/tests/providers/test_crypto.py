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


class FakeExchange:
    """Answers fetch_ohlcv like ccxt: [ms, o, h, l, c, v] rows, `limit` at a time, from `since`."""

    def __init__(self, days=500, fail=None):
        self.days, self.fail, self.calls = days, fail, []
        start = int(pd.Timestamp("2025-01-01", tz="UTC").timestamp() * 1000)
        self.rows = [[start + i * 86_400_000, 1.0 + i, 2.0 + i, 0.5 + i, 1.5 + i, 100.0] for i in range(days)]

    def fetch_ohlcv(self, symbol, timeframe, since=None, limit=None):
        self.calls.append((symbol, since))
        if self.fail:
            raise self.fail
        return [r for r in self.rows if r[0] >= since][:limit]


import pandas as pd  # noqa: E402


def test_ccxt_pages_through_history(monkeypatch):
    ex = FakeExchange(days=500)
    monkeypatch.setattr(crypto, "_exchange", lambda name: ex)
    df = crypto.fetch_ccxt("okx", "SOL", date(2025, 1, 1), limit=200)
    assert len(df) == 500 and df.index.is_monotonic_increasing and not df.index.duplicated().any()
    assert ex.calls[0][0] == "SOL/USDT" and len(ex.calls) == 3
    assert crypto.fetch_ccxt("kraken", "SOL", date(2025, 1, 1)).index[0] == pd.Timestamp("2025-01-01")
    assert ex.calls[-1][0] == "SOL/USD"


@responses.activate
def test_chain_falls_back_to_ccxt_exchanges_after_binance(monkeypatch):
    import ccxt

    responses.add(responses.GET, re.compile(r"https://api\.binance\.com/.*"), status=451)
    responses.add(responses.GET, re.compile(r"https://data-api\.binance\.vision/.*"), status=503)
    exchanges = {"okx": FakeExchange(fail=ccxt.BadSymbol("okx has no XYZ")), "kraken": FakeExchange(days=40)}
    monkeypatch.setattr(crypto, "_exchange", lambda name: exchanges[name])
    df, source = crypto.fetch_crypto_daily("XYZ", start=date(2025, 1, 1))
    assert source == "ccxt_kraken" and len(df) == 40


def test_ccxt_network_errors_count_for_the_breaker_but_unknown_symbols_do_not():
    import ccxt

    assert base._transient(ccxt.RateLimitExceeded("429"))
    assert base._transient(ccxt.ExchangeNotAvailable("down"))
    assert not base._transient(ccxt.BadSymbol("no such market"))


def test_ccxt_follows_the_standard_proxy_and_ca_settings(monkeypatch):
    monkeypatch.setattr(crypto, "_local", __import__("threading").local())
    assert crypto._exchange("kraken").session.trust_env is True
