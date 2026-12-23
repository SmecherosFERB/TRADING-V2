"""European funds instead of the US ones: same decisions, same money, another shopping list."""
from datetime import UTC, date, datetime

import pandas as pd
import pytest

from app import db
from app.config import set_overrides
from app.engine import funds, mybook
from app.store import BarStore


def bars(*closes, end="2026-12-23"):
    c = [float(x) for x in closes]
    return pd.DataFrame({k: c for k in ("open", "high", "low", "close")} | {"volume": 1e6}, pd.bdate_range(end=end, periods=len(c), name="date"))


@pytest.fixture
def world(tmp_path, monkeypatch):
    conn, store = db.connect(tmp_path / "t.db"), BarStore(tmp_path / "bars")
    db.put_settings(conn, {"capital": 10000})
    for s, p in (("SPY", 730), ("BIL", 91)):
        store.save("stocks", s, bars(p, p))
    today = pd.Timestamp.today().normalize()
    for s, p in (("VUAA", 140), ("IB01", 120)):
        store.save("europe", s, bars(p, p, end=today))
    plan = {"weights": {"SPY": 0.56, "BIL": 0.24}, "on": "2026-12-18"}

    def targets(conn, store, capital):
        book = [{"key": "core_book", "symbol": s, "market": "stocks", "amount": w * capital, "band_usd": 0.025 * capital,
                 "close": float(store.load("stocks", s)["close"].iloc[-1]), "rebalanced_on": plan["on"]} for s, w in plan["weights"].items()]
        return [*book, {"key": "crypto_trend", "symbol": "BTC", "market": "crypto", "amount": 0.1 * capital, "close": 50000.0, "rebalanced_on": plan["on"]}]
    monkeypatch.setattr(mybook, "current_targets", targets)
    yield conn, store, plan
    set_overrides({})


def test_the_same_money_buys_the_european_twin(world):
    conn, store, _ = world
    us = {o["symbol"]: o for o in mybook.orders(conn, store)}
    assert set(us) == {"SPY", "BIL", "BTC"} and us["SPY"]["stands_for"] is None
    set_overrides({"account.funds": "european"})
    eu = {o["symbol"]: o for o in mybook.orders(conn, store)}
    assert set(eu) == {"VUAA", "IB01", "BTC"}
    assert eu["VUAA"]["qty"] == 40 and eu["VUAA"]["amount"] == pytest.approx(us["SPY"]["amount"], abs=1)
    assert eu["VUAA"]["stands_for"] == "SPY" and eu["VUAA"]["isin"] == "IE00BFMXXD54"
    live = mybook.orders(conn, store, {("europe", "VUAA"): {"price": 112.0, "at": "now"}})
    assert next(o for o in live if o["symbol"] == "VUAA")["qty"] == 50
    assert ("europe", "VUAA") in mybook.wanted_symbols(conn, store)


def test_changing_funds_sells_the_old_ones_at_the_next_check(world):
    conn, store, plan = world
    mybook.record(conn, store, [{"key": "core_book", "symbol": s, "side": "buy", "qty": q, "price": p} for s, q, p in (("SPY", 7.6712, 730), ("BIL", 26.3736, 91))], date(2026, 12, 21))
    set_overrides({"account.funds": "european"})
    assert [o["symbol"] for o in mybook.orders(conn, store)] == ["BTC"]            # nothing changes in the middle of a week
    plan["on"] = "2026-12-24"
    todo = [(o["side"], o["symbol"], o["price"]) for o in mybook.orders(conn, store) if o["key"] == "core_book"]
    assert set(todo) == {("sell", "BIL", 91.0), ("sell", "SPY", 730.0), ("buy", "IB01", 120.0), ("buy", "VUAA", 140.0)}
    mybook.record(conn, store, [{"key": "core_book", "symbol": s, "side": d, "qty": q, "price": p} for d, s, q, p in
                                (("sell", "SPY", 7.6712, 730), ("sell", "BIL", 26.3736, 91), ("buy", "VUAA", 40, 140), ("buy", "IB01", 20, 120))], date(2026, 12, 28))
    store.save("europe", "VUAA", bars(140, 150, end=pd.Timestamp.today().normalize()))
    assert mybook.profit(conn, store) == pytest.approx(400)
    assert {h["symbol"]: h["value"] for h in mybook.held_now(conn, store)} == {"IB01": 2400, "VUAA": 6000}
    # going back: the European ones are sold at their own price, not looked up among US stocks
    set_overrides({})
    plan["on"] = "2027-01-01"
    back = {o["symbol"]: (o["side"], o["price"]) for o in mybook.orders(conn, store) if o["key"] == "core_book"}
    assert back["VUAA"] == ("sell", 150.0) and back["SPY"] == ("buy", 730.0)
    assert {p["market"] for p in mybook.as_positions(mybook.trades(conn))} == {"stocks"}      # taxed like shares


def test_no_price_means_no_list_instead_of_a_wrong_one(world, tmp_path):
    conn, _, _ = world
    empty = BarStore(tmp_path / "other")
    for s, p in (("SPY", 730), ("BIL", 91)):
        empty.save("stocks", s, bars(p, p))
    set_overrides({"account.funds": "european"})
    with pytest.raises(funds.NoFundPrice):
        mybook.orders(conn, empty)


def test_refresh_keeps_going_when_one_fund_fails_and_reports_payouts(tmp_path):
    store, now = BarStore(tmp_path), datetime(2026, 12, 23, 22, tzinfo=UTC)
    store.save("europe", "IDUP", bars(30, 30, 30, 30, end="2026-12-22"))

    def fetch(symbol, start):
        if symbol == "ICOM":
            raise RuntimeError("down")
        return (bars(29.7, 29.7, 29.7, 29.7, 29.6) if symbol == "IDUP" else bars(10, 11)), "yahoo"

    assert funds.refresh(store, now, fetch) == ["ICOM"]
    assert funds.adjustments(store) == [("IDUP", pytest.approx(0.99))] and funds.adjustments(store) == []
    assert float(store.load("europe", "VUAA")["close"].iloc[-1]) == 11


def test_a_price_in_the_wrong_unit_is_never_traded_on(world):
    conn, store, _ = world
    set_overrides({"account.funds": "european"})
    off = mybook.orders(conn, store, {("europe", "VUAA"): {"price": 14000.0, "at": "now"}})     # cents instead of dollars
    vuaa = next(o for o in off if o["symbol"] == "VUAA")
    assert vuaa["price"] == 140 and vuaa["live_at"] is None
    store.save("europe", "VUAA", bars(140, 140, 140, 14000, end=pd.Timestamp.today().normalize()))
    with pytest.raises(funds.NoFundPrice, match="VUAA"):
        mybook.orders(conn, store)


def test_prices_are_needed_while_european_funds_are_still_held(world):
    conn, store, _ = world
    assert not funds.needed(conn)
    set_overrides({"account.funds": "european"})
    assert funds.needed(conn)
    mybook.record(conn, store, [{"key": "core_book", "symbol": "VUAA", "side": "buy", "qty": 40, "price": 140}], date(2026, 12, 21))
    set_overrides({})
    assert funds.needed(conn)


def test_the_page_does_not_ask_a_dead_source_again_and_again(tmp_path, monkeypatch):
    store, asked = BarStore(tmp_path), []

    def fetch(symbol, start):
        asked.append(symbol)
        raise RuntimeError("down")
    monkeypatch.setattr(funds, "_tried", None)
    funds.fill_missing(store, fetch)
    funds.fill_missing(store, fetch)
    assert len(asked) == len(funds.EUROPEAN)
