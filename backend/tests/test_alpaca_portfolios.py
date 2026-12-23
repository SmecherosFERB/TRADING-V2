"""Portfolio rebalances to Alpaca paper (2026-12-23, G7): each portfolio trades only its own ledger, once per rebalance."""


from app import alpaca_portfolios as ap
from app import db


def t(key, sym, amount, close, market="stocks", on="2026-11-30"):
    return {"key": key, "symbol": sym, "market": market, "amount": amount, "close": close, "rebalanced_on": on}


def test_a_new_rebalance_buys_the_targets_and_sells_what_dropped_out():
    targets = [t("core_book", "SPY", 6000, 600), t("core_book", "GLD", 3000, 300),
               t("crypto_trend", "BTC", 5000, 100000, market="crypto", on="2026-12-20")]
    ledger = {("core_book", "SPY"): 8.0, ("core_book", "TLT"): 20.0}
    orders, done = ap.plan_orders(targets, ledger, last_sent={"core_book": "2026-10-31"})
    by = {(o["key"], o["symbol"]): o for o in orders}
    assert by[("core_book", "SPY")]["order"] == {"symbol": "SPY", "qty": "2", "side": "buy", "type": "market",
                                                       "time_in_force": "day", "client_order_id": "tv2pf-cb-SPY-2026-11-30"}
    assert by[("core_book", "GLD")]["delta"] == 10.0
    assert by[("core_book", "TLT")]["order"]["side"] == "sell" and by[("core_book", "TLT")]["order"]["qty"] == "20"
    btc = by[("crypto_trend", "BTC")]["order"]
    assert btc["symbol"] == "BTC/USD" and btc["qty"] == "0.05" and btc["time_in_force"] == "gtc"
    assert done == {"core_book": "2026-11-30", "crypto_trend": "2026-12-20"}


def test_nothing_is_sent_between_rebalances_or_for_dust():
    targets = [t("core_book", "SPY", 6000, 612)]                      # price moved since: no new rebalance
    orders, done = ap.plan_orders(targets, {("core_book", "SPY"): 10.0}, last_sent={"core_book": "2026-11-30"})
    assert orders == [] and done == {}
    tiny = [t("core_book", "SPY", 6004, 600, on="2026-12-31")]        # $4 difference: under the $10 minimum
    orders, done = ap.plan_orders(tiny, {("core_book", "SPY"): 10.0}, last_sent={})
    assert orders == [] and done == {"core_book": "2026-12-31"}


def test_a_small_drift_is_left_alone_but_entries_and_exits_always_trade():
    def plan(amount, held):
        x = t("core_book", "SPY", amount, 600) | {"band_usd": 500.0}
        return [o["delta"] for o in ap.plan_orders([x], {("core_book", "SPY"): held} if held else {}, {})[0]]
    assert plan(6400, 10.0) == [] and plan(6600, 10.0) == [1.0]
    assert plan(300, 0) == [0.5] and plan(0, 0.5) == [-0.5]


class FakeClient:
    def __init__(self, refuse=()):
        self.orders, self.refuse = [], set(refuse)

    def submit(self, order):
        from app.alpaca import AlpacaError
        if order["symbol"] in self.refuse:
            raise AlpacaError(422, "asset not found")
        self.orders.append(order)
        return {"id": f"o{len(self.orders)}", "status": "accepted"}


def test_sending_updates_the_ledger_and_retries_only_what_failed(tmp_path):
    conn = db.connect(tmp_path / "t.db")
    targets = [t("core_book", "SPY", 6000, 600), t("crypto_trend", "DOGE", 1000, 0.5, market="crypto", on="2026-12-20")]
    fake = FakeClient(refuse={"DOGE/USD"})
    res = ap.send_rebalances(conn, fake, targets)
    assert [r["status"] for r in res] == ["sent", "error"] and res[1]["reason"] == "asset not found"
    assert ap.ledger(conn)[("core_book", "SPY")] == 10.0 and ("crypto_trend", "DOGE") not in ap.ledger(conn)
    again = ap.send_rebalances(conn, FakeClient(), targets)                 # next run: SPY done, DOGE retried
    assert [(r["symbol"], r["status"]) for r in again] == [("DOGE", "sent")]
    assert ap.send_rebalances(conn, FakeClient(), targets) == []            # both done: nothing more
    assert ap.last_sent(conn) == {"core_book": "2026-11-30", "crypto_trend": "2026-12-20"}


def test_the_app_sends_the_portfolios_rebalance_through_the_api_and_shows_the_ledger(tmp_path, monkeypatch):
    import numpy as np
    import pandas as pd
    from fastapi.testclient import TestClient

    from app.api import create_app
    from app.scheduler import Runner
    from app.store import BarStore

    store = BarStore(tmp_path / "bars")
    for sym, top in (("BTC", 90000.0), ("ETH", 3000.0)):
        c = np.linspace(top / 2, top, 120)
        idx = pd.date_range(end="2026-12-22", periods=120, freq="D", name="date")
        store.save("crypto", sym, pd.DataFrame({"open": c, "high": c, "low": c, "close": c, "volume": 1e7}, index=idx))
    sent = []

    class Fake:
        def submit(self, order):
            sent.append(order)
            return {"id": "x"}

    monkeypatch.setattr("app.alpaca.client_from_settings", lambda: Fake())
    client = TestClient(create_app(data_dir=tmp_path, start_scheduler=False, runner=Runner(lambda m: None)))
    db.put_settings(db.connect(tmp_path / "trading.db"), {"capital": 20000})
    res = client.post("/api/alpaca/portfolios/send").json()["results"]
    fast = [r for r in res if r["key"] == "crypto_trend"]
    assert {r["symbol"] for r in fast} == {"BTC", "ETH"} and all(r["status"] == "sent" for r in fast)
    assert {o["symbol"] for o in sent} >= {"BTC/USD", "ETH/USD"}
    assert client.post("/api/alpaca/portfolios/send").json()["results"] == []           # same rebalance: once only
    monkeypatch.setattr("app.alpaca.client_from_settings", lambda: None)
    st = client.get("/api/alpaca/status").json()
    assert any(h["key"] == "crypto_trend" and h["symbol"] == "BTC" for h in st["portfolios"]["holdings"])
    assert st["portfolios"]["last_sent"]["crypto_trend"]


def test_an_order_alpaca_took_before_the_connection_broke_is_recorded_with_its_real_size(tmp_path):
    """The reply is lost, the retry is refused as a duplicate: without the lookup the next week would buy it again."""
    import requests

    from app.alpaca import AlpacaError

    class Flaky:
        def __init__(self, status="filled", filled="10"):
            self.book, self.status, self.filled = {}, status, filled

        def submit(self, order):
            if order["client_order_id"] in self.book:
                raise AlpacaError(422, "client_order_id must be unique")
            self.book[order["client_order_id"]] = order
            raise requests.ConnectionError

        def order_by_client_id(self, cid):
            return {**self.book[cid], "id": "a1", "status": self.status, "filled_qty": self.filled}

    for name, client, held in (("a", Flaky(), 10.0), ("b", Flaky("canceled", "4"), 4.0), ("c", Flaky("rejected", "0"), None)):
        conn = db.connect(tmp_path / f"{name}.db")
        assert ap.send_rebalances(conn, client, [t("core_book", "SPY", 6000, 600)])[0]["status"] == "error"
        res = ap.send_rebalances(conn, client, [t("core_book", "SPY", 6000, 594)])         # next day, another price
        assert res[0]["status"] == "already sent"
        assert ap.ledger(conn).get(("core_book", "SPY")) == held
        assert ap.send_rebalances(conn, client, [t("core_book", "SPY", 6000, 594)]) == []


def test_a_crypto_exit_sells_what_is_really_there_after_the_fee(tmp_path):
    """Alpaca takes its fee out of the coins bought: selling the ordered quantity would be refused for ever."""
    class Fees(FakeClient):
        def positions(self):
            return [{"symbol": "ETHUSD", "qty": "0.997500800", "qty_available": "0.997500800"}, {"symbol": "SPY", "qty": "3"}]

    conn = db.connect(tmp_path / "t.db")
    client = Fees()
    ap.send_rebalances(conn, client, [t("crypto_trend", "ETH", 2000, 2000, market="crypto", on="2026-12-13")])
    ap.send_rebalances(conn, client, [t("crypto_trend", "ETH", 0, 2000, market="crypto", on="2026-12-20")])
    assert [(o["side"], float(o["qty"])) for o in client.orders] == [("buy", 1.0), ("sell", 0.9975)]      # rounded down
    assert ap.ledger(conn) == {}


class Broker(FakeClient):
    """Remembers orders; `fill` decides what became of them."""

    def __init__(self):
        super().__init__()
        self.state = {}

    def order_by_client_id(self, cid):
        return self.state.get(cid, {"status": "accepted"})


def test_sells_go_first_so_the_buys_have_the_cash():
    orders, _ = ap.plan_orders([t("core_book", "GLD", 3000, 300), t("core_book", "SPY", 0, 600)], {("core_book", "SPY"): 5.0}, {})
    assert [(o["order"]["side"], o["symbol"]) for o in orders] == [("sell", "SPY"), ("buy", "GLD")]


def test_the_ledger_follows_what_was_really_filled_and_the_cost_is_measured_at_the_open(tmp_path):
    import pandas as pd

    from app.store import BarStore

    conn, store, client = db.connect(tmp_path / "t.db"), BarStore(tmp_path / "bars"), Broker()
    ap.send_rebalances(conn, client, [t("core_book", "SPY", 6000, 600), t("core_book", "GLD", 3000, 300)])
    assert ap.sync_orders(conn, client, store) == 0 and ap.fills(conn) == []                 # still waiting for the open
    client.state = {"tv2pf-cb-SPY-2026-11-30": {"status": "filled", "filled_qty": "10", "filled_avg_price": "606.06", "filled_at": "2026-12-01T14:30:01Z"},
                    "tv2pf-cb-GLD-2026-11-30": {"status": "expired", "filled_qty": "4", "filled_avg_price": "301", "filled_at": "2026-12-01T14:31:00Z"}}
    assert ap.sync_orders(conn, client, store) == 2
    assert ap.ledger(conn) == {("core_book", "SPY"): 10.0, ("core_book", "GLD"): 4.0}
    assert ap.costs(conn)["stocks"]["n"] == 0                                                # the day's bar is not there yet
    idx = pd.DatetimeIndex(["2026-11-30", "2026-12-01"], name="date")
    store.save("stocks", "SPY", pd.DataFrame({"open": [599.0, 606.0], "high": 610.0, "low": 590.0, "close": 600.0, "volume": 1e6}, index=idx))
    assert ap.sync_orders(conn, client, store) == 0
    assert ap.costs(conn)["stocks"] == {"n": 1, "avg_pct": 0.0099}                           # against the open, not Monday's close


def test_a_sell_that_did_not_happen_goes_back_into_the_ledger(tmp_path):
    conn, client = db.connect(tmp_path / "t.db"), Broker()
    ap.send_rebalances(conn, client, [t("core_book", "SPY", 6000, 600)])
    ap.send_rebalances(conn, client, [t("core_book", "SPY", 0, 600, on="2026-12-07")])
    assert ap.ledger(conn) == {}
    client.state = {"tv2pf-cb-SPY-2026-12-07": {"status": "canceled", "filled_qty": "0"}}
    ap.sync_orders(conn, client, None)
    assert ap.ledger(conn) == {("core_book", "SPY"): 10.0}


def test_t_bills_pay_for_the_funds_that_trade_whatever_the_band():
    """As in the simulation: a small change is left alone, and T-bills take exactly what the other funds leave."""
    def book(spy, gld, bil, band=1000.0):
        return [t("core_book", s, a, 100) | {"band_usd": band} for s, a in (("SPY", spy), ("GLD", gld), ("BIL", bil))]
    held = {("core_book", "SPY"): 20.0, ("core_book", "GLD"): 30.0, ("core_book", "BIL"): 50.0}

    def deltas(targets, whole=False):
        return {o["symbol"]: round(o["delta"], 4) for o in ap.plan_orders(targets, held, {}, whole=whole)[0]}

    # SPY 20% → 35% trades; GLD 30% → 25% is inside the 10% band and stays, so T-bills go to 35%, not to the 40% asked for
    assert deltas(book(3500, 2500, 4000)) == {"SPY": 15.0, "BIL": -15.0}
    # T-bills alone would be inside the band (−9%), but SPY's buy has to be paid for
    assert deltas(book(3200, 2700, 4100)) == {"SPY": 12.0, "BIL": -12.0}
    # nothing else trades: T-bills are left alone too
    assert deltas(book(2500, 3000, 4500)) == {}
    # the others grew inside their band: T-bills are asked for as what is left (5000, held), not as the 6200 of the plan
    assert deltas(book(1200, 2100, 6700)) == {}
    # GLD stays at 30% and SPY wants 80%: together over 100%, so both are cut back to fit and T-bills go to zero
    d = deltas(book(8000, 2100, 0))
    assert d["BIL"] == -50.0 and round(20 + d["SPY"] + 30 + d["GLD"], 2) == 101.0 and d["GLD"] < 0
    # whole shares: never more T-bills than there is money for
    assert deltas(book(3500, 2500, 3950), whole=True)["BIL"] == -16.0
