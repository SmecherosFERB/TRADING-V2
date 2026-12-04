import re
from pathlib import Path

import pandas as pd
import pytest
import responses

from app.providers import base, enrich
from tests.factories import make_bars

FIX = Path(__file__).parent.parent / "fixtures"


@pytest.fixture(autouse=True)
def _no_sleep(monkeypatch):
    monkeypatch.setattr("app.providers.http.time.sleep", lambda s: None)
    base.STATUS.clear()


@responses.activate
def test_profile_and_short_parse():
    responses.add(responses.POST, "https://scanner.tradingview.com/america/scan",
                  body=(FIX / "tv_profile.json").read_text())
    responses.add(responses.GET, re.compile(r"https://api\.nasdaq\.com/api/quote/ABSI/short-interest.*"),
                  body=(FIX / "nasdaq_short_interest.json").read_text())
    p = enrich.fetch_profile("ABSI")
    assert p["sector"] == "Health Technology" and p["industry"] == "Biotechnology"
    assert p["float_shares"] > 1e8 and p["premarket_close"] == 9.56
    s = enrich.fetch_short_interest("ABSI")
    assert s["shares"] == 35_662_173 and s["settlement_date"] == "2026-11-13" and s["days_to_cover"] > 8


def test_sector_etf_map():
    assert enrich.sector_etf("Health Technology", "Biotechnology") == "XBI"
    assert enrich.sector_etf("Electronic Technology", "Semiconductors") == "SMH"
    assert enrich.sector_etf("Finance", "Major Banks") == "XLF"
    assert enrich.sector_etf("Something", "Else") == "SPY"


def _bars(n=300, end="2026-12-01", start=10.0, step=0.0):
    b = make_bars([start + i * step for i in range(n)])
    b.index = pd.bdate_range(end=end, periods=n, name="date")
    return b


def test_big_moves_from_bars():
    b = _bars(start=10.0)
    b.iloc[-8, b.columns.get_loc("close")] = 8.7   # -13%
    b.iloc[-5, b.columns.get_loc("close")] = 11.0  # big up
    moves = enrich.big_moves(b, "2026-12-01", news=[{"title": "Company news", "published": f"{b.index[-8].date()}T12:00:00+00:00"}])
    days = [m["date"] for m in moves]
    assert str(b.index[-8].date()) in days
    first = next(m for m in moves if m["date"] == str(b.index[-8].date()))
    assert first["change"] < -0.1 and first["headlines"] == ["Company news"]


def test_build_enrichment_all_sources_down():
    def boom(*a, **k):
        raise RuntimeError("down")

    sig = {"symbol": "ABSI", "market": "stocks", "signal_date": "2026-12-01", "context": None}
    out = enrich.build_enrichment(sig, _bars(), fetch_profile=boom, fetch_short=boom, fetch_bars=boom)
    assert out["profile"] is None and out["short"] is None and out["etf"] is None
    assert set(out["unavailable"]) == {"profile", "short_interest", "sector_etf"}


def test_build_enrichment_etf_as_of_signal_date():
    stock = _bars(start=10.0, step=0.02)
    etf = _bars(start=100.0, step=0.0, end="2026-12-10", n=310)

    out = enrich.build_enrichment(
        {"symbol": "ABSI", "market": "stocks", "signal_date": "2026-12-01", "context": None}, stock,
        fetch_profile=lambda s: {"sector": "Health Technology", "industry": "Biotechnology", "float_shares": 1e8,
                                 "premarket_close": None, "premarket_change": None},
        fetch_short=lambda s: {"shares": 2e7, "days_to_cover": 5.0, "settlement_date": "2026-11-13"},
        fetch_bars=lambda sym: etf)
    assert out["etf"]["symbol"] == "XBI" and out["etf"]["as_of"] == "2026-12-01"
    assert out["etf"]["ret_3m"] == pytest.approx(0.0) and out["etf"]["rs_3m"] > 0
    assert out["short"]["pct_float"] == pytest.approx(0.2)


def test_big_moves_volatile_stock_keeps_the_largest_five():
    import numpy as np

    rng = np.random.default_rng(3)
    closes = [10.0]
    for _ in range(299):
        closes.append(closes[-1] * (1 + rng.choice([-0.06, 0.06])))  # median |move| 6%
    b = make_bars(closes)
    b.index = pd.bdate_range(end="2026-12-01", periods=300, name="date")
    b.iloc[-8, b.columns.get_loc("close")] = b["close"].iloc[-9] * 0.885   # -11.5%
    b.iloc[-5, b.columns.get_loc("close")] = b["close"].iloc[-6] * 1.129   # +12.9%
    moves = enrich.big_moves(b, "2026-12-01")
    assert len(moves) <= 5
    assert str(b.index[-8].date()) in [m["date"] for m in moves]
    assert [m["date"] for m in moves] == sorted(m["date"] for m in moves)


def test_enrichment_runs_in_parallel_within_budget():
    import threading
    import time

    def pause(sec):
        threading.Event().wait(sec)  # time.sleep is patched to a no-op by the module fixture

    def slow_profile(sym):
        pause(0.4)
        return {"sector": "Finance", "industry": "Major Banks", "float_shares": 1e8, "premarket_close": None,
                "premarket_change": None}

    def slow_short(sym):
        pause(0.4)
        return {"shares": 1e6, "days_to_cover": 1.0, "settlement_date": "2026-11-13"}

    def hang(sym):
        pause(3)
        return _bars()

    t = time.time()
    out = enrich.build_enrichment({"symbol": "X", "market": "stocks", "signal_date": "2026-12-01", "context": None},
                                  _bars(), fetch_profile=slow_profile, fetch_short=slow_short, fetch_bars=hang,
                                  budget=1.0)
    assert time.time() - t < 1.8
    assert out["profile"] is not None and out["short"] is not None
    assert "sector_etf" in out["unavailable"]


def test_big_moves_get_dated_headlines():
    b = _bars(start=10.0)
    b.iloc[-8, b.columns.get_loc("close")] = 8.7
    calls = []

    def dated(symbol, market, start, end):
        calls.append((start, end))
        return [{"title": "Analyst downgrade", "published": "2026-11-20T10:00:00+00:00", "link": "x", "source": "G"}]

    out = enrich.build_enrichment({"symbol": "ABSI", "market": "stocks", "signal_date": "2026-12-01", "context": None},
                                  b, fetch_profile=lambda s: {}, fetch_short=lambda s: {"shares": 1, "days_to_cover": 1,
                                  "settlement_date": "2026-11-13"}, fetch_bars=None, fetch_dated=dated)
    mv = next(m for m in out["big_moves"] if m["date"] == str(b.index[-8].date()))
    assert mv["search_headlines"] == ["Analyst downgrade"] and calls


@responses.activate
def test_insiders_parse():
    responses.add(responses.GET, re.compile(r"https://api\.nasdaq\.com/api/company/ABSI/insider-trades.*"),
                  body=(FIX / "nasdaq_insiders.json").read_text())
    ins = enrich.fetch_insiders("ABSI")
    assert ins["summary"] == {"buys_3m": 0, "sells_3m": 4, "buys_12m": 17, "sells_12m": 18,
                              "net_shares_3m": -125865, "net_shares_12m": 448720}
    t = ins["trades"][0]
    assert t["insider"] == "MCCLAIN SEAN" and t["date"] == "2026-10-29" and t["shares"] == 79860 and t["price"] == 12.10
    assert len(ins["trades"]) <= 10


@responses.activate
def test_insiders_shape_change_raises():
    responses.add(responses.GET, re.compile(r"https://api\.nasdaq\.com/.*"), json={"data": None})
    with pytest.raises((TypeError, KeyError)):
        enrich.fetch_insiders("ABSI")


def test_enrichment_includes_insiders_or_unavailable():
    sig = {"symbol": "X", "market": "stocks", "signal_date": "2026-12-01", "context": None}

    def boom(*a, **k):
        raise RuntimeError("down")

    out = enrich.build_enrichment(sig, _bars(), fetch_profile=boom, fetch_short=boom, fetch_bars=None,
                                  fetch_insiders=lambda s: {"summary": {"buys_3m": 1}, "trades": []})
    assert out["insiders"]["summary"]["buys_3m"] == 1
    out2 = enrich.build_enrichment(sig, _bars(), fetch_profile=boom, fetch_short=boom, fetch_bars=None,
                                   fetch_insiders=boom)
    assert out2["insiders"] is None and "insiders" in out2["unavailable"]



def test_market_levels_truncated_at_signal_date(tmp_path):
    from datetime import date

    from app.store import BarStore

    store = BarStore(tmp_path)
    spy = _bars(n=320, end="2026-12-10", start=400.0, step=0.5)  # continues past the signal date
    store.save("stocks", "SPY", spy)
    lv = enrich.market_levels(store, date(2026, 12, 1))
    upto = spy[spy.index <= "2026-12-01"]["close"]
    s = lv["SPY"]
    assert s["as_of"] == "2026-12-01" and s["close"] == pytest.approx(upto.iloc[-1])
    assert s["sma50"] == pytest.approx(upto.iloc[-50:].mean()) and s["sma200"] == pytest.approx(upto.iloc[-200:].mean())
    assert s["pct_vs_sma50"] == pytest.approx(upto.iloc[-1] / upto.iloc[-50:].mean() - 1)
    hi = spy[spy.index <= "2026-12-01"]["high"].iloc[-252:].max()  # intraday highs, not closes
    assert s["pct_from_52w_high"] == pytest.approx(upto.iloc[-1] / hi - 1)
    assert "QQQ" not in lv


@responses.activate
def test_fetch_session_vwap_regular_hours():
    import json
    from datetime import UTC, date, datetime, time
    from zoneinfo import ZoneInfo

    raw = json.loads((FIX / "yahoo_5m.json").read_text())
    responses.add(responses.GET, re.compile(r"https://query1\.finance\.yahoo\.com/v8/finance/chart/ABSI.*"),
                  json=raw)
    s = enrich.fetch_session("ABSI", date(2026, 12, 1))
    r = raw["chart"]["result"][0]
    q = r["indicators"]["quote"][0]
    ny = ZoneInfo("America/New_York")
    num = den = 0.0
    highs, lows = [], []
    for i, t in enumerate(r["timestamp"]):
        ts = datetime.fromtimestamp(t, UTC).astimezone(ny)
        if ts.date() != date(2026, 12, 1) or not time(9, 30) <= ts.time() < time(16, 0):
            continue
        if None in (q["high"][i], q["low"][i], q["close"][i], q["volume"][i]):
            continue
        num += (q["high"][i] + q["low"][i] + q["close"][i]) / 3 * q["volume"][i]
        den += q["volume"][i]
        highs.append(q["high"][i])
        lows.append(q["low"][i])
    assert s["vwap"] == pytest.approx(num / den) and s["high"] == max(highs) and s["low"] == min(lows)
    assert s["low"] <= s["vwap"] <= s["high"] and s["volume"] == den


@responses.activate
def test_fetch_session_day_outside_data_raises():
    from datetime import date

    responses.add(responses.GET, re.compile(r"https://query1\.finance\.yahoo\.com/.*"),
                  body=(FIX / "yahoo_5m.json").read_text())
    with pytest.raises(ValueError):
        enrich.fetch_session("ABSI", date(2026, 10, 1))


def test_enrichment_adds_levels_and_session():
    sig = {"symbol": "X", "market": "stocks", "signal_date": "2026-12-01", "context": None}

    def boom(*a, **k):
        raise RuntimeError("down")

    lv = {"SPY": {"as_of": "2026-12-01", "close": 600.0}}
    out = enrich.build_enrichment(sig, _bars(), fetch_profile=boom, fetch_short=boom, fetch_bars=None,
                                  fetch_levels=lambda d: lv, fetch_session=lambda s, d, m: {"vwap": 10.0})
    assert out["market_levels"] == lv and out["session"] == {"vwap": 10.0}
    out2 = enrich.build_enrichment(dict(sig, market="crypto"), _bars(), fetch_profile=boom, fetch_short=boom,
                                   fetch_levels=boom, fetch_session=boom)
    assert out2["session"] is None and {"session", "market_levels"} <= set(out2["unavailable"])



def test_dated_search_runs_alongside_other_sources():
    """A slow news search must not starve the other export sources of the shared time budget."""
    import threading

    sig = {"symbol": "X", "market": "stocks", "signal_date": "2026-12-01", "context": None}
    b = _bars(start=10.0)
    b.iloc[-8, b.columns.get_loc("close")] = 8.7

    def slow_dated(*a):
        threading.Event().wait(2.5)
        return []

    def slowish(sym):
        threading.Event().wait(1.5)
        return {"shares": 100, "days_to_cover": 1.0, "settlement_date": "2026-11-13"}

    out = enrich.build_enrichment(sig, b, fetch_profile=lambda s: {}, fetch_short=slowish, fetch_bars=None,
                                  budget=3.0, fetch_dated=slow_dated)
    assert out["short"] is not None and "short_interest" not in out["unavailable"]



@responses.activate
def test_session_range_includes_zero_volume_bars():
    import json
    from datetime import date

    raw = json.loads((FIX / "yahoo_5m.json").read_text())
    r = raw["chart"]["result"][0]
    q = r["indicators"]["quote"][0]
    # zero the volume of the bar with the day's highest high (Dec 1 regular session)
    from datetime import UTC, datetime, time
    from zoneinfo import ZoneInfo

    ny = ZoneInfo("America/New_York")
    idx = [i for i, t in enumerate(r["timestamp"])
           if (lt := datetime.fromtimestamp(t, UTC).astimezone(ny)).date() == date(2026, 12, 1)
           and time(9, 30) <= lt.time() < time(16, 0) and q["high"][i] is not None]
    top = max(idx, key=lambda i: q["high"][i])
    q["volume"][top] = 0
    responses.add(responses.GET, re.compile(r"https://query1\.finance\.yahoo\.com/.*"), json=raw)
    s = enrich.fetch_session("ABSI", date(2026, 12, 1))
    assert s["high"] == q["high"][top]


@responses.activate
def test_insiders_null_table_means_no_trades():
    import json

    raw = json.loads((FIX / "nasdaq_insiders.json").read_text())
    raw["data"]["transactionTable"] = {"table": None}
    responses.add(responses.GET, re.compile(r"https://api\.nasdaq\.com/.*"), json=raw)
    assert enrich.fetch_insiders("ABSI")["trades"] == []



@responses.activate
def test_insider_trades_flag_open_market():
    responses.add(responses.GET, re.compile(r"https://api\.nasdaq\.com/api/company/ABSI/insider-trades.*"),
                  body=(FIX / "nasdaq_insiders.json").read_text())
    trades = enrich.fetch_insiders("ABSI")["trades"]
    by_type = {t["type"]: t["open_market"] for t in trades}
    assert by_type["Buy"] is True and by_type["Disposition (Non Open Market)"] is False



def test_automatic_plan_trades_are_open_market():
    from app.providers.enrich import classify_insider_type

    assert classify_insider_type("Automatic Sell") == (True, True)
    assert classify_insider_type("Automatic Buy") == (True, True)
    assert classify_insider_type("Sell") == (True, False)
    assert classify_insider_type("Disposition (Non Open Market)") == (False, False)
    assert classify_insider_type("Option Execute") == (False, False)


@responses.activate
def test_profile_symbol_not_found_is_not_a_source_failure():
    from app.providers.base import STATUS

    STATUS.pop("tradingview_profile", None)
    responses.add(responses.POST, "https://scanner.tradingview.com/america/scan", json={"data": [], "totalCount": 0})
    import pytest
    with pytest.raises(enrich.SymbolNotFound):
        enrich.fetch_profile("ZZZZ")
    assert STATUS["tradingview_profile"].ok
