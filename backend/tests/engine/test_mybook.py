"""The portfolios' trades you place yourself: the list, what you confirmed, and what it is worth."""
from datetime import UTC, date, datetime

import pandas as pd
import pytest

from app import db
from app.config import set_overrides
from app.engine import mybook
from app.store import BarStore


def bars(*closes, end="2026-12-22"):
    c = [float(x) for x in closes]
    idx = pd.bdate_range(end=end, periods=len(c), name="date")
    return pd.DataFrame({"open": c, "high": c, "low": c, "close": c, "volume": 1e6}, index=idx)


def fill(symbol, side, qty, price, key="core_book"):
    return {"key": key, "symbol": symbol, "side": side, "qty": qty, "price": price}


@pytest.fixture
def world(tmp_path, monkeypatch):
    conn, store = db.connect(tmp_path / "t.db"), BarStore(tmp_path / "bars")
    db.put_settings(conn, {"capital": 10000})
    store.save("stocks", "SPY", bars(590, 600))
    store.save("stocks", "BIL", bars(91, 91))
    plan = {"weights": {"SPY": 0.6, "BIL": 0.4}, "on": "2026-12-18"}

    def targets(conn, store, capital):
        return [{"key": "core_book", "symbol": s, "market": "stocks", "amount": w * capital, "band_usd": 0.025 * capital,
                 "close": float(store.load("stocks", s)["close"].iloc[-1]), "rebalanced_on": plan["on"]} for s, w in plan["weights"].items()]
    monkeypatch.setattr(mybook, "current_targets", targets)
    return conn, store, plan


def test_the_list_empties_once_you_confirm_and_comes_back_with_the_next_check(world):
    conn, store, plan = world
    todo = {o["symbol"]: o for o in mybook.orders(conn, store)}
    assert todo["SPY"]["side"] == "buy" and todo["SPY"]["qty"] == 10 and todo["SPY"]["amount"] == 6000
    assert mybook.record(conn, store, [fill("SPY", "buy", 10, 601), fill("BIL", "buy", 43, 91)], date(2026, 12, 21)) == 2
    assert mybook.orders(conn, store) == []
    plan.update(weights={"BIL": 1.0}, on="2026-12-24")
    after = mybook.orders(conn, store)
    assert [(o["side"], o["symbol"]) for o in after] == [("sell", "SPY"), ("buy", "BIL")]      # the sale pays for the purchase
    assert after[0]["qty"] == 10 and after[0]["price"] == 600


def test_live_prices_size_the_trades(world):
    conn, store, _ = world
    o = {x["symbol"]: x for x in mybook.orders(conn, store, {("stocks", "SPY"): {"price": 500.0, "at": "now"}})}
    assert o["SPY"]["qty"] == 12 and o["SPY"]["live_at"] == "now" and o["BIL"]["live_at"] is None


def test_profit_is_put_to_work_and_an_undo_takes_it_back(world):
    conn, store, _ = world
    mybook.record(conn, store, [fill("SPY", "buy", 10, 500)], date(2026, 12, 21))
    assert mybook.profit(conn, store) == 1000 and mybook.capital_now(conn, store) == 11000
    assert mybook.undo(conn) == 1 and mybook.capital_now(conn, store) == 10000


def test_only_what_is_on_the_list_and_in_the_portfolio_can_be_confirmed(world):
    conn, store, plan = world
    with pytest.raises(ValueError, match="not on the list"):
        mybook.record(conn, store, [fill("TSLA", "buy", 1, 100)], date(2026, 12, 21))
    with pytest.raises(ValueError, match="You hold 0 SPY"):
        mybook.record(conn, store, [fill("SPY", "sell", 1, 600)], date(2026, 12, 21))
    mybook.record(conn, store, [fill("SPY", "buy", 10, 600)], date(2026, 12, 21))
    with pytest.raises(ValueError, match="not on the list"):                                   # a second click
        mybook.record(conn, store, [fill("SPY", "buy", 10, 600)], date(2026, 12, 21))


def test_t_bill_interest_counts_as_profit_and_a_split_only_changes_the_shares(world):
    conn, store, _ = world
    mybook.record(conn, store, [fill("BIL", "buy", 40, 91.3), fill("SPY", "buy", 10, 600)], date(2026, 12, 1))
    mybook.rescale(conn, "stocks", "BIL", 0.9967, date(2026, 12, 2))                           # the monthly payout
    assert mybook.profit(conn, store) == pytest.approx(40 * (91 - 91.3 * 0.9967))
    mybook.rescale(conn, "stocks", "SPY", 0.5, date(2026, 12, 2))
    store.save("stocks", "SPY", bars(295, 300))
    assert mybook.holdings(mybook.trades(conn))[("core_book", "SPY")] == 20
    mybook.rescale(conn, "stocks", "SPY", 0.5, date(2026, 12, 1))                              # bought that day: already at the new price
    assert mybook.holdings(mybook.trades(conn))[("core_book", "SPY")] == 20


def test_the_account_value_holds_the_portfolios_and_lists_each_holding_once(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient

    from app.api import create_app
    from app.scheduler import Runner

    client = TestClient(create_app(data_dir=tmp_path, start_scheduler=False, runner=Runner(lambda m: None)))
    conn, store = db.connect(tmp_path / "trading.db"), BarStore(tmp_path / "bars")
    db.put_settings(conn, {"capital": 10000})
    store.save("stocks", "SPY", bars(600, 600, 610, 620))
    store.save("crypto", "BTC", bars(100, 100, 100, 100))
    monkeypatch.setattr(mybook, "current_targets", lambda conn, store, capital: [
        {"key": k, "symbol": s, "market": m, "amount": 5000, "close": c, "rebalanced_on": "2026-12-18"}
        for k, s, m, c in (("core_book", "SPY", "stocks", 600), ("crypto_trend", "BTC", "crypto", 100))])
    monkeypatch.setattr("app.providers.live.last_prices", lambda symbols: {})
    assert "no prices yet for" in client.get("/api/portfolios/trades").json()["waiting"]
    monkeypatch.setattr("app.engine.portfolio_track.waiting", lambda *a: {})      # these worlds have only a few symbols
    assert len(client.get("/api/portfolios/trades").json()["orders"]) == 2
    body = {"traded_on": "2026-12-18", "fills": [fill("SPY", "buy", 5, 600), fill("BTC", "buy", 2, 90, "crypto_trend")]}
    assert client.post("/api/portfolios/trades", json=body).json() == {"recorded": 2}
    assert client.post("/api/portfolios/trades", json=body).status_code == 409
    d = client.get("/api/account/equity").json()
    assert d["value"] == 10120 and d["positions_open"] == 2 and d["open_pnl"] == 120 and d["realized_pnl"] == 0
    assert {(c["symbol"], c["portfolio"], c["total"]) for c in d["contributions"]} == {("SPY", "Core book", 100), ("BTC", "Fast crypto trend", 20)}
    assert client.get("/api/portfolios/trades").json()["holdings"][0]["value"] == 3100
    assert client.delete("/api/portfolios/trades/last").json() == {"removed": 2}
    assert client.get("/api/account/equity").json()["value"] == 10000


def test_the_phone_alert_waits_for_a_check_that_is_one_close_away_and_says_when_to_trade(world, monkeypatch):
    from app.alerts import new_trades
    monkeypatch.setattr("app.engine.portfolio_track.waiting", lambda *a: {})
    conn, store, _ = world
    assert new_trades(conn, store, datetime(2026, 12, 23, 22, tzinfo=UTC)) is None             # checked again on Thursday
    text = new_trades(conn, store, datetime(2026, 12, 24, 19, tzinfo=UTC))                       # after that check it is told, not lost
    opens = datetime(2026, 12, 28, 14, 30, tzinfo=UTC).astimezone()
    assert text == f"buy BIL, SPY (New York opens {opens:%A %H:%M})"


def test_the_phone_alert_names_new_trades_once_per_check(world, monkeypatch):
    monkeypatch.setattr("app.engine.portfolio_track.checked_next", lambda *a: {})
    monkeypatch.setattr("app.alerts.opening", lambda *a: "")
    from app.alerts import new_trades, run_message
    assert new_trades(*world[:2]) is None                                   # most funds have no price yet
    monkeypatch.setattr("app.engine.portfolio_track.waiting", lambda *a: {})      # these worlds have only a few symbols
    conn, store, plan = world
    assert new_trades(conn, store) == "buy BIL, SPY"
    assert new_trades(conn, store) is None                                  # told once
    mybook.record(conn, store, [fill("SPY", "buy", 10, 600), fill("BIL", "buy", 43, 91)], date(2026, 12, 21))
    plan.update(weights={"BIL": 1.0}, on="2026-12-24")
    text = run_message("stocks", [], 0, None, None, trades=new_trades(conn, store))
    assert text == "US stocks run done. Portfolio trades to place: sell SPY; buy BIL. Open the app for the details."


def test_trades_you_forgot_are_told_once_more_two_sessions_later(world, monkeypatch):
    from app.alerts import forgotten_trades, new_trades
    monkeypatch.setattr("app.engine.portfolio_track.checked_next", lambda *a: {})
    monkeypatch.setattr("app.engine.portfolio_track.waiting", lambda *a: {})
    monkeypatch.setattr("app.alerts.opening", lambda *a: "")
    conn, store, plan = world
    monday, tuesday = datetime(2026, 12, 21, 22, tzinfo=UTC), datetime(2026, 12, 22, 22, tzinfo=UTC)
    new_trades(conn, store, monday)
    assert forgotten_trades(conn, store, tuesday) is None                   # never confirmed a trade here: only looking
    mybook.record(conn, store, [fill("SPY", "buy", 10, 600), fill("BIL", "buy", 43, 91)], date(2026, 12, 14))
    plan.update(weights={"BIL": 1.0}, on="2026-12-24")
    after = [datetime(2026, 12, d, 22, tzinfo=UTC) for d in (26, 28, 29, 30)]     # Saturday, Monday, Tuesday, Wednesday
    assert forgotten_trades(conn, store, after[2]) is None                  # not told yet, so not forgotten either
    assert new_trades(conn, store, after[0]) == "sell SPY; buy BIL"
    assert [forgotten_trades(conn, store, t) for t in after] == [None, None, "sell SPY; buy BIL", None]


def test_a_weekly_check_that_asks_for_nothing_stays_that_way_when_prices_move(world):
    conn, store, plan = world
    mybook.record(conn, store, [fill("SPY", "buy", 10, 600), fill("BIL", "buy", 43.956, 91)], date(2026, 12, 21))
    plan.update(on="2026-12-24")
    mybook.decide(conn, store)                                              # the run after the check: all inside the band
    assert mybook.orders(conn, store) == []
    crash = {("stocks", "SPY"): {"price": 540.0, "at": "now"}}
    assert mybook.orders(conn, store, crash) == []
    store.save("stocks", "SPY", bars(600, 540))
    assert mybook.orders(conn, store) == []
    mybook.undo(conn)                                                       # not bought after all: the list is needed again
    assert {o["symbol"] for o in mybook.orders(conn, store)} == {"SPY", "BIL"}


def test_a_trade_that_was_asked_for_stays_on_the_list_until_the_next_check(world):
    conn, store, plan = world
    mybook.record(conn, store, [fill("SPY", "buy", 10, 600), fill("BIL", "buy", 43.956, 91)], date(2026, 12, 21))
    plan.update(weights={"SPY": 0.57, "BIL": 0.43}, on="2026-12-24")        # 3% less: just over the 2.5% band
    mybook.decide(conn, store)
    assert {(o["side"], o["symbol"]) for o in mybook.orders(conn, store)} == {("sell", "SPY"), ("buy", "BIL")}
    cheaper = {("stocks", "SPY"): {"price": 588.0, "at": "now"}}            # now inside the band, still asked for
    assert {(o["side"], o["symbol"]) for o in mybook.orders(conn, store, cheaper)} == {("sell", "SPY"), ("buy", "BIL")}
    db.put_settings(conn, {"capital": 20000})                               # a new amount to invest: a new list
    assert {(o["side"], o["symbol"]) for o in mybook.orders(conn, store)} == {("buy", "SPY"), ("buy", "BIL")}


def test_whole_shares_only_with_t_bills_taking_the_rest(world):
    from app.config import set_overrides
    conn, store, plan = world
    plan["weights"] = {"SPY": 0.17, "BIL": 0.83}                             # 2.83 shares of SPY
    try:
        set_overrides({"account.whole_shares": True})
        todo = {o["symbol"]: o["qty"] for o in mybook.orders(conn, store)}
        assert todo == {"SPY": 3, "BIL": 90}                                 # 10,000 − 1,800 = 8,200 → 90 units at 91
        assert 3 * 600 + 90 * 91 <= 10000
        mybook.record(conn, store, [fill("SPY", "buy", 3, 600), fill("BIL", "buy", 90, 91)], date(2026, 12, 21))
        plan.update(weights={"SPY": 0.16, "BIL": 0.84}, on="2026-12-24")
        assert mybook.orders(conn, store) == []                              # 2.67 is still nearest to 3
        plan.update(weights={"SPY": 0.05, "BIL": 0.95}, on="2026-12-31")
        assert {(o["side"], o["symbol"], o["qty"]) for o in mybook.orders(conn, store)} == {("sell", "SPY", 2), ("buy", "BIL", 13)}   # 0.83 → 1
    finally:
        set_overrides({})


def test_whole_shares_never_cost_more_than_the_portfolio_has():
    """Every fund rounds up and there are no T-bills to take it from: the ones rounded up most go back down."""
    def t(sym, amount, close):
        return {"key": "core_book", "symbol": sym, "market": "stocks", "amount": amount, "close": close}
    set_overrides({"account.whole_shares": True})
    got = {x["symbol"]: x["amount"] for x in mybook._whole([t("SPY", 1100, 700), t("GLD", 760, 400), t("IEF", 940, 90), t("BIL", 0, 91)])}
    # nearest: SPY 2, GLD 2, IEF 10 = 3100 of 2800; SPY was rounded up the most, so it goes back to 1
    assert got == {"SPY": 700, "GLD": 800, "IEF": 900, "BIL": 364}


def test_a_trade_newer_than_the_last_close_is_worth_what_was_paid(world):
    conn, store, _ = world
    last = store.load("stocks", "SPY")["close"]
    day, close = last.index[-1].date(), float(last.iloc[-1])
    after = date.fromordinal(day.toordinal() + 1)
    mybook.record(conn, store, [fill("SPY", "buy", 10, close + 7)], after)                   # bought at a live price, above yesterday's close
    assert mybook.profit(conn, store) == 0
    h = mybook.held_now(conn, store)[0]
    assert (h["value"], h["profit"]) == (10 * (close + 7), 0)
    conn.execute("UPDATE my_portfolio_trades SET traded_on = ?", (day.isoformat(),))          # that day's close is known: a real loss
    assert mybook.profit(conn, store) == -70
    assert mybook.held_now(conn, store)[0]["profit"] == -70


def test_a_sale_newer_than_the_last_close_counts_at_its_own_price(world):
    conn, store, plan = world
    last = store.load("stocks", "SPY")["close"]
    day, close = last.index[-1].date(), float(last.iloc[-1])
    mybook.record(conn, store, [fill("SPY", "buy", 10, close - 5)], day)
    plan.update(weights={"BIL": 1.0}, on="2026-12-24")
    mybook.record(conn, store, [fill("SPY", "sell", 10, close + 2)], date.fromordinal(day.toordinal() + 1))
    assert mybook.profit(conn, store) == 70


def test_the_list_never_costs_more_than_the_cash_there_is(world):
    """Coins that grew past their share leave less for the Core book: T-bills first, then the rest."""
    conn, store, plan = world
    store.save("crypto", "BTC", bars(100, 100))
    mybook.trades(conn)
    conn.execute("INSERT INTO my_portfolio_trades(batch, key, symbol, market, qty, price, traded_on, rebalance, paid_price, paid_qty)"
                 " VALUES ('a','crypto_trend','BTC','crypto',5,100,'2026-12-21','2026-12-20',100,5)")
    todo = {o["symbol"]: o for o in mybook.orders(conn, store)}
    assert todo["SPY"]["amount"] == 6000 and todo["BIL"]["amount"] == pytest.approx(3500, abs=0.05)
    conn.execute("UPDATE my_portfolio_trades SET qty = 50, paid_qty = 50")
    todo = {o["symbol"]: o for o in mybook.orders(conn, store)}
    assert "BIL" not in todo and todo["SPY"]["amount"] == pytest.approx(5000, abs=0.1)
    set_overrides({"account.whole_shares": True})
    todo = {o["symbol"]: o for o in mybook.orders(conn, store)}
    assert todo["SPY"]["qty"] == 8 and todo["SPY"]["amount"] == 4800
    conn.execute("UPDATE my_portfolio_trades SET qty = 101, paid_qty = 101")           # more than the account: buy nothing on top
    assert mybook.orders(conn, store) == []


@pytest.fixture
def simple(world, monkeypatch):
    """60% SPY at 600, 40% IEF at 90, T-bills only for what whole shares leave over."""
    conn, store, plan = world
    store.save("stocks", "IEF", bars(90, 90))
    plan["weights"] = {"SPY": 0.6, "IEF": 0.4, "BIL": 0.0}
    whole = mybook.current_targets
    monkeypatch.setattr(mybook, "current_targets", lambda *a: [t | {"band_usd": 0.1 * a[2], "simple": True} for t in whole(*a)])
    mybook.record(conn, store, [fill("SPY", "buy", 10, 600), fill("IEF", "buy", 44.4444, 90)], date(2026, 12, 21))
    return conn, store, plan


def listed(conn, store):
    return [(o["side"], o["symbol"], round(o["amount"])) for o in mybook.orders(conn, store)]


def test_a_deposit_in_the_simple_mix_is_one_order_and_never_t_bills(simple):
    conn, store, plan = simple
    plan["on"] = "2026-12-24"
    assert listed(conn, store) == []                                                         # nothing moved: nothing to do
    db.put_settings(conn, {"capital": 10_100})
    assert listed(conn, store) == []                                                         # 1% waits for more
    db.put_settings(conn, {"capital": 10_300})
    assert listed(conn, store) == [("buy", "SPY", 300)]
    mybook.decide(conn, store)
    assert listed(conn, store) == [("buy", "SPY", 300)]                                      # the same once it is written down
    db.put_settings(conn, {"capital": 20_000})
    assert listed(conn, store) == [("buy", "IEF", 4000), ("buy", "SPY", 6000)]


def test_the_simple_mix_is_set_back_when_it_is_ten_points_off(simple):
    conn, store, plan = simple
    plan["on"] = "2026-12-24"
    store.save("stocks", "SPY", bars(600, 800))                                              # 8,000 of 12,000: 7 points off
    assert listed(conn, store) == []
    store.save("stocks", "SPY", bars(600, 1000))                                             # 10,000 of 14,000: 11 points off
    assert listed(conn, store) == [("sell", "SPY", 1600), ("buy", "IEF", 1600)]


def test_whole_shares_in_the_simple_mix_leave_the_rest_in_t_bills(simple):
    conn, store, plan = simple
    set_overrides({"account.whole_shares": True})
    plan["on"] = "2026-12-24"
    db.put_settings(conn, {"capital": 11_000})
    assert listed(conn, store) == [("buy", "IEF", 270), ("buy", "SPY", 600)]          # what is left buys no whole share
