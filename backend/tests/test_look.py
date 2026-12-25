import numpy as np
import pandas as pd
import pytest
import requests
from fastapi.testclient import TestClient

from app import db
from app.api import create_app
from app.config import set_overrides
from app.engine.look import facts, worst_fall
from app.look_api import day_change
from app.providers import fx, look
from app.store import BarStore


def bars(closes, end="2026-12-23", freq="B"):
    c = np.asarray(closes, dtype=float)
    return pd.DataFrame({"open": c, "high": c * 1.01, "low": c * 0.99, "close": c, "volume": 1e6}, index=pd.bdate_range(end=end, periods=len(c)) if freq == "B" else pd.date_range(end=end, periods=len(c)))


def test_returns_go_back_to_the_same_day_of_the_month_and_stop_where_the_history_does():
    f = facts(bars(np.linspace(100, 150, 150)))                              # about seven months of prices
    assert f["returns"]["12"] is None and f["returns"]["6"] == pytest.approx(150 / 106.4 - 1, abs=0.02)
    assert f["average_200"] is None and f["spy"] is None and f["price"] == 150


def test_the_worst_fall_has_its_top_its_bottom_and_where_the_price_is_now():
    w = worst_fall(bars([100, 120, 60, 90])["close"])
    assert w == {"depth": -0.5, "from": "2026-12-21", "to": "2026-12-22", "now": -0.25}


def test_next_to_spy_on_the_days_both_traded():
    rng = np.random.default_rng(1)
    r = rng.normal(0.0005, 0.01, 1400)
    spy, own = 100 * np.exp(np.cumsum(r)), 100 * np.exp(np.cumsum(3 * r))
    f = facts(bars(own), bars(spy))
    assert f["spy"]["wild"] == pytest.approx(3, abs=0.1) and f["spy"]["together"] > 0.98
    assert set(f["spy"]["grown"]) == {"1", "5"} and f["spy"]["grown"]["1"]["spy"] == pytest.approx(1000 * spy[-1] / spy[-262], rel=0.03)


def test_money_in_another_currency_is_compared_in_dollars(monkeypatch):
    own, spy = bars(np.full(600, 50.0)), bars(np.full(600, 100.0))
    half = own.index[300]
    monkeypatch.setattr(fx, "rates", lambda store, currency: pd.Series([4.0, 5.0], index=[own.index[0].date(), half.date()]) if currency == "GBP" else None)
    f = facts(own, spy, fx.in_dollars(None, own["close"], "GBp"))
    assert f["spy"]["grown"]["1"] == {"own": 1000, "spy": 1000} and f["returns"]["12"] == 0
    monkeypatch.setattr(fx, "rates", lambda store, currency: pd.Series([4.0, 5.0], index=[own.index[0].date(), own.index[-100].date()]))
    assert facts(own, spy, fx.in_dollars(None, own["close"], "RON"))["spy"]["grown"]["1"]["own"] == 800          # the leu fell, the price did not
    monkeypatch.setattr(fx, "rates", lambda store, currency: None)
    assert fx.in_dollars(None, own["close"], "TRY") is None


def test_a_coin_is_compared_on_weekdays_only():
    f = facts(bars(np.linspace(100, 200, 500), freq="D"), bars(np.linspace(100, 110, 400)))
    assert f["spy"] is not None and f["on"] == "2026-12-23"


def test_too_few_days_say_nothing():
    with pytest.raises(ValueError, match="too few"):
        facts(bars([1, 2, 3]))


def test_foreign_listings_and_us_share_classes():
    assert [look.is_foreign(s) for s in ("TLV.RO", "VWCE.DE", "VUAA.L", "BRK.B", "NVDA")] == [True, True, True, False, False]


class Answer:
    def __init__(self, payload):
        self.payload = payload

    def json(self):
        return self.payload


def test_search_keeps_stocks_funds_and_coins(monkeypatch):
    look._searches.clear()
    monkeypatch.setattr(look.http, "get", lambda *a, **k: Answer({"quotes": [
        {"symbol": "SOL-USD", "quoteType": "CRYPTOCURRENCY", "shortname": "Solana USD"}, {"symbol": "SOL-CAD", "quoteType": "CRYPTOCURRENCY"},
        {"symbol": "BRK-B", "quoteType": "EQUITY", "longname": "Berkshire", "exchDisp": "NYSE"}, {"symbol": "ES=F", "quoteType": "FUTURE"}]}))
    assert [(f["symbol"], f["market"], f["name"]) for f in look.search("so")] == [("SOL", "crypto", "Solana"), ("BRK.B", "stocks", "Berkshire")]


@pytest.fixture
def client(tmp_path, monkeypatch):
    look._bars.clear()
    monkeypatch.setattr("app.look_api.last_prices", lambda s: {})
    monkeypatch.setattr("app.look_api.look.search", lambda q: [])
    store = BarStore(tmp_path / "bars")
    store.save("stocks", "SPY", bars(np.linspace(400, 600, 900)))
    conn = db.connect(tmp_path / "trading.db")
    db.put_names(conn, "stocks", {"NVDA": "NVIDIA Corporation"})
    conn.close()
    return TestClient(create_app(data_dir=tmp_path, start_scheduler=False))


def test_a_symbol_the_app_does_not_follow_is_downloaded_and_not_kept(client, tmp_path, monkeypatch):
    monkeypatch.setattr("app.look_api.look.bars", lambda m, s, now: (bars(np.linspace(50, 100, 900)), "USD"))
    d = client.get("/api/look/stocks/nvda").json()
    assert d["symbol"] == "NVDA" and d["name"] == "NVIDIA Corporation" and len(d["bars"]) == 520 and d["spy"]["grown"]["1"]["own"] > 1000
    assert d["app"] == {"holds": [], "position": False, "signal": None, "scanned": False, "watched": False, "can_hold": [], "can_watch": True}
    assert not (tmp_path / "bars" / "stocks" / "NVDA.parquet").exists()


def test_an_unknown_symbol_is_a_plain_404_and_no_source_is_blamed(client, monkeypatch):
    def nothing(*a):
        raise requests.HTTPError("404")
    monkeypatch.setattr("app.look_api.look.bars", nothing)
    r = client.get("/api/look/stocks/NOPE")
    assert r.status_code == 404 and "No prices found for NOPE" in r.json()["detail"]
    assert client.get("/api/look/stocks/a%20b").status_code == 422


def test_search_finds_known_names_without_the_internet(client, monkeypatch):
    def down(q):
        raise requests.ConnectionError
    monkeypatch.setattr("app.look_api.look.search", down)
    assert client.get("/api/look/search", params={"q": "nvidia"}).json()[0]["symbol"] == "NVDA"
    assert client.get("/api/look/search", params={"q": "zzz"}).json() == []


def test_bitcoin_can_be_held_by_two_portfolios_until_one_is_switched_off(client, monkeypatch):
    monkeypatch.setattr("app.look_api.look.bars", lambda m, s, now: (bars(np.linspace(50, 100, 900), freq="D"), "USD"))
    assert client.get("/api/look/crypto/BTC").json()["app"]["can_hold"] == ["Core book", "Fast crypto trend"]
    set_overrides({"strategies.core_book.enabled": False})
    assert client.get("/api/look/crypto/BTC").json()["app"]["can_hold"] == ["Fast crypto trend"]


def test_the_strip_shows_today_when_there_is_a_newer_price_and_the_last_day_otherwise():
    close = bars([100, 110])["close"]                                        # the last one from Dec 23
    assert day_change(close, None, "stocks") == (110, pytest.approx(0.1))
    assert day_change(close, {"price": 110.0, "at": "2026-12-23T21:00:00+00:00"}, "stocks") == (110, pytest.approx(0.1))
    assert day_change(close, {"price": 99.0, "at": "2026-12-24T15:00:00+00:00"}, "stocks") == (99, pytest.approx(-0.1))
    assert day_change(close, {"price": 1.0, "at": "2026-12-24T15:00:00+00:00"}, "stocks")[0] == 110      # a mistake of the source


def test_the_strip_always_has_spy(client):
    got = client.get("/api/look/tape").json()
    assert got[0]["symbol"] == "SPY" and got[0]["price"] == 600 and got[0]["look"] == "SPY"
