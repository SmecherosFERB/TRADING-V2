import re
from pathlib import Path

import pytest
import responses

from app.providers import base, macro

FIX = Path(__file__).parent.parent / "fixtures"


@pytest.fixture(autouse=True)
def _no_sleep(monkeypatch):
    monkeypatch.setattr("app.providers.http.time.sleep", lambda s: None)
    base.STATUS.clear()


@responses.activate
def test_fetch_breadth_parses_columns():
    responses.add(responses.GET, macro.BREADTH_URL, body=(FIX / "breadth.csv").read_text())
    df = macro.fetch_breadth()
    assert {"Breadth_Index_8MA", "Breadth_200MA_Trend"} <= set(df.columns)
    assert df.index.is_monotonic_increasing and len(df) == 320


@responses.activate
def test_fetch_uptrend_keeps_all_worksheet():
    responses.add(responses.GET, macro.UPTREND_URL, body=(FIX / "uptrend.csv").read_text())
    df = macro.fetch_uptrend()
    assert len(df) > 0 and {"ratio", "ma_10", "trend"} <= set(df.columns)


@responses.activate
def test_fetch_vix_drops_dots():
    body = (FIX / "fred_vix.csv").read_text() + "2026-12-01,.\n"
    responses.add(responses.GET, re.compile(r"https://fred\.stlouisfed\.org/.*"), body=body)
    s = macro.fetch_vix()
    assert s.notna().all() and len(s) == 60


@responses.activate
def test_fetch_btc_dominance():
    responses.add(responses.GET, macro.COINGECKO_GLOBAL, body=(FIX / "coingecko_global.json").read_text())
    v = macro.fetch_btc_dominance()
    assert 20 < v < 90


@responses.activate
def test_funding_falls_back_to_okx(monkeypatch):
    import ccxt

    class Gate:
        def fetch_funding_rate(self, symbol):
            raise ccxt.BadSymbol("no market")

    monkeypatch.setattr("app.providers.crypto._exchange", lambda name: Gate())
    responses.add(responses.GET, re.compile(r"https://fapi\.binance\.com/.*"), status=451)
    responses.add(
        responses.GET,
        re.compile(r"https://www\.okx\.com/.*BTC-USDT-SWAP.*"),
        body=(FIX / "okx_funding.json").read_text(),
    )
    responses.add(responses.GET, re.compile(r"https://www\.okx\.com/.*NOPE-USDT-SWAP.*"), status=400)
    out = macro.fetch_funding(["BTC", "NOPE"])
    assert set(out) == {"BTC"}
    assert abs(out["BTC"]) < 0.01


@responses.activate
def test_fetch_vix_reads_the_exchange_first():
    responses.add(responses.GET, macro.CBOE_VIX, body="DATE,OPEN,HIGH,LOW,CLOSE\n12/21/2026,17.7,17.9,16.8,17.0\n12/22/2026,17.5,18.2,17.0,17.35\n")
    s = macro.fetch_vix()
    assert s.iloc[-1] == 17.35 and str(s.index[-1].date()) == "2026-12-22"


@responses.activate
def test_fetch_vix_falls_back_to_yahoo():
    responses.add(responses.GET, macro.CBOE_VIX, status=503)
    responses.add(responses.GET, re.compile(r"https://query1\.finance\.yahoo\.com/.*VIX.*"),
                  body=(FIX / "yahoo_vix_1mo.json").read_text())
    s = macro.fetch_vix()
    assert len(s) > 10 and 5 < s.iloc[-1] < 90
    assert base.STATUS["cboe"].ok is False


@responses.activate
def test_funding_falls_back_to_ccxt_gate(monkeypatch):
    responses.add(responses.GET, re.compile(r"https://fapi\.binance\.com/.*"), status=451)
    responses.add(responses.GET, re.compile(r"https://www\.okx\.com/.*"), status=503)

    class Gate:
        def fetch_funding_rate(self, symbol):
            assert symbol == "ETH/USDT:USDT"
            return {"fundingRate": 0.00012}

    monkeypatch.setattr("app.providers.crypto._exchange", lambda name: Gate())
    monkeypatch.setattr("app.providers.http.time.sleep", lambda s: None)
    assert macro.fetch_funding(["ETH"]) == {"ETH": 0.00012}
