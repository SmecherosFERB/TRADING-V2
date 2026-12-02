import json
import re
from pathlib import Path

import pytest
import responses

from app.providers import base, universe

FIX = Path(__file__).parent.parent / "fixtures"


@pytest.fixture(autouse=True)
def _no_sleep(monkeypatch):
    monkeypatch.setattr("app.providers.http.time.sleep", lambda s: None)
    base.STATUS.clear()


@responses.activate
def test_tv_universe_filters_dollar_volume():
    payload = json.loads((FIX / "tv_scan.json").read_text())
    payload["data"].append({"s": "NYSE:TINY", "d": ["TINY", 12.0, 1000.0, 1e8, "Finance"]})
    payload["data"].append({"s": "NYSE:BA/PA", "d": ["BA/PA", 60.0, 1e7, 1e9, "Electronic Technology"]})
    responses.add(responses.POST, "https://scanner.tradingview.com/america/scan", json=payload)
    syms, source = universe.get_universe("stocks", [])
    assert source == "tradingview"
    assert "AAPL" in syms and "TINY" not in syms and "BA/PA" not in syms


@responses.activate
def test_stock_universe_falls_back_to_static_csv():
    responses.add(responses.POST, "https://scanner.tradingview.com/america/scan", status=500)
    syms, source = universe.get_universe("stocks", [])
    assert source == "static"
    assert len(syms) > 300 and "AAPL" in syms
    assert not any("/" in s for s in syms)


@responses.activate
def test_crypto_universe_excludes_stables_wrapped_and_non_binance():
    markets = json.loads((FIX / "coingecko_markets.json").read_text())
    markets.append({"symbol": "wbeth", "name": "Wrapped Beacon ETH"})
    responses.add(responses.GET, re.compile(r"https://api\.coingecko\.com/api/v3/coins/markets.*"), json=markets)
    responses.add(
        responses.GET,
        re.compile(r"https://data-api\.binance\.vision/api/v3/exchangeInfo.*"),
        body=(FIX / "binance_exchange_info.json").read_text(),
    )
    syms, source = universe.get_universe("crypto", [])
    assert source == "coingecko"
    assert "BTC" in syms and "ETH" in syms and "SOL" in syms
    for bad in ("USDT", "USDC", "USDE", "DAI", "USDS", "RLUSD", "PYUSD", "WBETH", "FIGR_HELOC", "XAUT"):
        assert bad not in syms


@responses.activate
def test_watchlist_merged():
    responses.add(responses.POST, "https://scanner.tradingview.com/america/scan", status=500)
    syms, _ = universe.get_universe("stocks", ["zzzz", "AAPL"])
    assert "ZZZZ" in syms and syms.count("AAPL") == 1
    assert syms == sorted(syms)
