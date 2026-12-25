"""Alpaca paper trading: today's stock BUYs go to the user's free Alpaca paper account as bracket orders."""
import copy
from datetime import UTC, date, datetime

import pytest
from fastapi.testclient import TestClient

from app import alpaca, db
from app.api import create_app
from app.scheduler import Runner
from tests.test_db import make_signal


class FakeAlpaca:
    """Stands in for paper-api.alpaca.markets: records orders, rejects a repeated client_order_id like Alpaca does."""

    def __init__(self):
        self.orders: list[dict] = []
        self.calls: list[tuple[str, str]] = []

    def request(self, method, url, json=None, headers=None, timeout=None, params=None):
        assert url.startswith("https://paper-api.alpaca.markets/v2/")          # paper only, never live
        assert headers["APCA-API-KEY-ID"] == "KEY" and headers["APCA-API-SECRET-KEY"] == "SECRET"
        self.calls.append((method, url))
        path = url.split("/v2/")[1]
        if method == "POST" and path == "orders":
            if any(o["client_order_id"] == json["client_order_id"] for o in self.orders):
                return Resp(422, {"code": 40010001, "message": "client_order_id must be unique"})
            self.orders.append(json)
            return Resp(200, {"id": f"ord-{len(self.orders)}", "status": "accepted", **json})
        if path == "account":
            return Resp(200, {"status": "ACTIVE", "equity": "100000", "cash": "100000", "buying_power": "200000"})
        if path == "positions":
            return Resp(200, [{"symbol": "AAA", "qty": "10", "avg_entry_price": "100", "market_value": "1010", "unrealized_pl": "10"}])
        if path == "orders":
            return Resp(200, self.orders)
        return Resp(404, {"message": "not found"})


class Resp:
    def __init__(self, status, body):
        self.status_code, self._body = status, body

    def json(self):
        return self._body


def signal(**kw):
    s = {"id": 7, "market": "stocks", "symbol": "AAA", "entry_type": "buy_stop", "entry": 100.004, "stop": 94.9,
         "target_2r": 110.2, "action_now": {"action": "buy", "qty": 19}}
    s.update(kw)
    return s


def test_a_buy_stop_signal_becomes_a_bracket_order():
    o = alpaca.order_for(signal())
    assert o == {"symbol": "AAA", "qty": "19", "side": "buy", "type": "stop", "stop_price": "100.00",
                 "time_in_force": "gtc", "order_class": "bracket", "client_order_id": "tv2-7",
                 "take_profit": {"limit_price": "110.20"}, "stop_loss": {"stop_price": "94.90"}}
    m = alpaca.order_for(signal(entry_type="next_open", entry=0.5123, stop=0.45, target_2r=0.64))
    assert m["type"] == "market" and "stop_price" not in m
    assert m["stop_loss"] == {"stop_price": "0.4500"}                           # under $1: 4 decimals


def test_the_optional_price_cap_turns_orders_into_limit_orders():
    from app.config import set_overrides
    set_overrides({"alpaca.price_cap": True, "alpaca.price_cap_r": 0.25})
    try:
        o = alpaca.order_for(signal())                                      # entry 100, stop 94.90: 1R = 5.10
        m = alpaca.order_for(signal(entry_type="next_open"))
    finally:
        set_overrides({})
    assert o["type"] == "stop_limit" and o["stop_price"] == "100.00" and o["limit_price"] == "101.28"
    assert m["type"] == "limit" and m["limit_price"] == "101.28"


def test_send_buys_sends_each_signal_once():
    fake = FakeAlpaca()
    client = alpaca.Alpaca("KEY", "SECRET", session=fake)
    log: dict = {}
    res = alpaca.send_buys(client, [signal(), signal(id=8, symbol="BBB")], log)
    assert [r["status"] for r in res] == ["sent", "sent"] and len(fake.orders) == 2
    res = alpaca.send_buys(client, [signal(), signal(id=8, symbol="BBB")], log)     # the next run, same signals
    assert [r["status"] for r in res] == ["already sent", "already sent"] and len(fake.orders) == 2


def test_alpaca_refusing_a_repeat_counts_as_already_sent():
    fake = FakeAlpaca()
    client = alpaca.Alpaca("KEY", "SECRET", session=fake)
    alpaca.send_buys(client, [signal()], {})
    res = alpaca.send_buys(client, [signal()], {})                              # our log was lost, Alpaca remembers
    assert res[0]["status"] == "already sent" and len(fake.orders) == 1


def test_only_long_stock_buys_with_whole_shares_are_sent():
    fake = FakeAlpaca()
    client = alpaca.Alpaca("KEY", "SECRET", session=fake)
    res = alpaca.send_buys(client, [signal(market="crypto"), signal(id=9, action_now={"action": "short", "qty": 5}),
                                    signal(id=10, action_now={"action": "buy", "qty": 0.4}),
                                    signal(id=11, action_now={"action": "wait", "qty": 0})], {})
    assert fake.orders == [] and {r["status"] for r in res} == {"skipped"}


@pytest.fixture
def app_conn(tmp_path, monkeypatch):
    fake = FakeAlpaca()
    monkeypatch.setattr(alpaca, "_session", lambda: fake)
    client = TestClient(create_app(data_dir=tmp_path, start_scheduler=False, runner=Runner(lambda m: None)))
    conn = db.connect(tmp_path / "trading.db")
    return client, conn, fake


def configure(client, auto=False):
    r = client.put("/api/admin/settings", json={"alpaca.enabled": True, "alpaca.auto": auto, "alpaca.key_id": "KEY",
                                                 "alpaca.secret": "SECRET"})
    assert r.status_code == 200


def test_status_without_keys_says_how_to_set_it_up(app_conn):
    client, _, fake = app_conn
    st = client.get("/api/alpaca/status").json()
    assert st["configured"] is False and st["enabled"] is False and fake.calls == []
    assert client.post("/api/alpaca/send").status_code == 400


def test_secret_is_never_sent_back_to_the_browser(app_conn):
    client, *_ = app_conn
    configure(client)
    fields = {f["key"]: f for f in client.get("/api/admin/settings").json()}
    assert fields["alpaca.secret"]["value"] == "•••• set" and "SECRET" not in str(client.get("/api/alpaca/status").json())


def test_send_todays_buys_from_the_app(app_conn):
    client, conn, fake = app_conn
    configure(client)
    run = db.start_run(conn, "stocks", date(2026, 12, 1))
    sid = db.upsert_signal(conn, run, make_signal("AAA", "confirmed"))
    db.upsert_signal(conn, run, make_signal("BBB", "watch"))                    # WAIT: not sent
    res = client.post("/api/alpaca/send").json()
    sent = [r for r in res["results"] if r["status"] == "sent"]
    assert [r["symbol"] for r in sent] == ["AAA"] and fake.orders[0]["client_order_id"] == f"tv2-{sid}"
    st = client.get("/api/alpaca/status").json()
    assert st["account"]["equity"] == 100000 and st["positions"][0]["symbol"] == "AAA"
    assert st["sent"][0]["symbol"] == "AAA" and st["sent"][0]["status"] == "sent"
    assert client.post("/api/alpaca/send").json()["results"][0]["status"] == "already sent"


def test_after_a_stocks_run_buys_are_sent_only_when_auto_is_on(app_conn):
    client, conn, fake = app_conn
    run = db.start_run(conn, "stocks", date(2026, 12, 1))
    db.upsert_signal(conn, run, make_signal("AAA", "confirmed"))
    configure(client, auto=False)
    alpaca.after_stocks_run(conn)
    assert fake.orders == []
    configure(client, auto=True)
    alpaca.after_stocks_run(conn)
    assert len(fake.orders) == 1


# --- automatic paper fills and slippage (design 2026-12-12, U6) -------------------------------------------------
class FilledAlpaca:
    """Alpaca's GET orders (nested) with one filled bracket: entry filled, then later its stop leg."""

    def __init__(self, sid, entry_fill="100.50", exit_leg=None):
        legs = [{"id": "tp", "type": "limit", "status": "new", "side": "sell"},
                {"id": "sl", "type": "stop", "status": "new", "side": "sell"}]
        if exit_leg:
            legs[1 if exit_leg[0] == "stop" else 0].update(status="filled", filled_avg_price=exit_leg[1],
                                                          filled_qty="10", filled_at="2026-12-08T15:00:00Z")
        self.data = [{"id": "o1", "client_order_id": f"tv2-{sid}", "symbol": "AAA", "side": "buy", "status": "filled",
                      "filled_avg_price": entry_fill, "filled_qty": "10", "filled_at": "2026-12-02T14:31:00Z", "legs": legs},
                     {"id": "o2", "client_order_id": "manual-1", "symbol": "ZZZ", "status": "filled",
                      "filled_avg_price": "5", "filled_qty": "1", "filled_at": "2026-12-02T14:31:00Z", "legs": []}]
        self.params = None

    def request(self, method, url, json=None, headers=None, timeout=None, params=None):
        assert url.startswith("https://paper-api.alpaca.markets/v2/")
        self.params = params
        return Resp(200, self.data)


def make_db(tmp_path):
    tmp_path.mkdir(parents=True, exist_ok=True)
    conn = db.connect(tmp_path / "t.db")
    run = db.start_run(conn, "stocks", date(2026, 12, 1))
    sid = db.upsert_signal(conn, run, make_signal("AAA"))          # entry 100, stop 94.9, target 110.2
    return conn, sid


def test_a_filled_entry_becomes_a_position_at_its_real_price_with_its_slippage(tmp_path):
    conn, sid = make_db(tmp_path)
    fake = FilledAlpaca(sid)
    res = alpaca.sync_fills(conn, alpaca.Alpaca("KEY", "SECRET", session=fake))
    assert fake.params["nested"] == "true" and res["opened"] == 1 and res["closed"] == 0
    p = db.list_positions(conn, "open")[0]
    assert p["symbol"] == "AAA" and p["entry"] == 100.5 and p["qty"] == 10 and p["opened_at"] == "2026-12-02"
    assert p["note"].startswith("Alpaca paper fill")
    s = alpaca.slippage_summary(conn)
    assert s["n"] == 1 and s["avg_pct"] == pytest.approx(0.5) and s["avg_r"] == pytest.approx(0.5 / 5.1, abs=1e-3)
    assert alpaca.sync_fills(conn, alpaca.Alpaca("KEY", "SECRET", session=fake))["opened"] == 0   # only once
    assert all(x["symbol"] != "ZZZ" for x in db.list_positions(conn))                           # not the app's order


def test_a_filled_stop_or_target_closes_the_position_it_opened_and_hand_entries_are_left_alone(tmp_path):
    conn, sid = make_db(tmp_path)
    alpaca.sync_fills(conn, alpaca.Alpaca("KEY", "SECRET", session=FilledAlpaca(sid)))
    res = alpaca.sync_fills(conn, alpaca.Alpaca("KEY", "SECRET", session=FilledAlpaca(sid, exit_leg=("stop", "94.70"))))
    assert res["closed"] == 1
    c = db.list_positions(conn, "closed")[0]
    assert c["exit_price"] == 94.7 and c["closed_at"] == "2026-12-08"
    conn2, sid2 = make_db(tmp_path / "b")
    db.add_position(conn2, db.get_signal(conn2, sid2), 101.0, 5, date(2026, 12, 2), "Tech", "bought by hand")
    res = alpaca.sync_fills(conn2, alpaca.Alpaca("KEY", "SECRET", session=FilledAlpaca(sid2, exit_leg=("stop", "94.70"))))
    assert res["opened"] == 0 and res["closed"] == 0 and db.list_positions(conn2, "open")[0]["entry"] == 101.0


class OldAlpaca(FilledAlpaca):
    """Knows more orders than its list shows; an open order can be cancelled."""

    def request(self, method, url, json=None, headers=None, timeout=None, params=None):
        if method == "DELETE":
            next(o for o in self.data if o["id"] == url.split("/")[-1])["status"] = "canceled"
            return Resp(204, {})
        if "/orders/" in url:
            assert params == {"nested": "true"}
            return Resp(200, copy.deepcopy(next(o for o in self.data if o["id"] == url.split("/")[-1])))
        return Resp(200, copy.deepcopy([o for o in self.data if not o.get("old")]))


def test_an_entry_missed_in_its_session_is_cancelled_and_what_was_bought_before_that_is_recorded(tmp_path):
    conn, sid = make_db(tmp_path)                                  # signal of Tuesday December 1
    fake = OldAlpaca(sid)
    fake.data[0].update(status="partially_filled", filled_qty="4")
    client = alpaca.Alpaca("KEY", "SECRET", session=fake)
    during = datetime(2026, 12, 2, 16, 0, tzinfo=UTC)
    assert alpaca.sync_fills(conn, client, during)["opened"] == 0 and fake.data[0]["status"] == "partially_filled"
    after = datetime(2026, 12, 2, 22, 0, tzinfo=UTC)
    alpaca.sync_fills(conn, client, after)
    assert fake.data[0]["status"] == "canceled"
    assert alpaca.sync_fills(conn, client, after)["opened"] == 1
    assert db.list_positions(conn, "open")[0]["qty"] == 4


def test_the_exit_of_a_position_older_than_alpacas_list_is_still_seen(tmp_path):
    conn, sid = make_db(tmp_path)
    alpaca.save_results(conn, [{"signal_id": sid, "symbol": "AAA", "status": "sent", "order_id": "o1"}])
    alpaca.sync_fills(conn, alpaca.Alpaca("KEY", "SECRET", session=OldAlpaca(sid)))
    later = OldAlpaca(sid, exit_leg=("target", "110.20"))
    later.data[0]["old"] = True
    assert alpaca.sync_fills(conn, alpaca.Alpaca("KEY", "SECRET", session=later))["closed"] == 1
    assert db.list_positions(conn, "closed")[0]["exit_price"] == 110.2


def test_sending_again_keeps_the_fill_already_read(tmp_path):
    conn, sid = make_db(tmp_path)
    alpaca.save_results(conn, [{"signal_id": sid, "symbol": "AAA", "status": "sent", "order_id": "ord-1"}])
    alpaca._record_fill(conn, sid, "AAA", {"price": 101.0, "slippage_pct": 1.0})
    alpaca.save_results(conn, [{"signal_id": sid, "symbol": "AAA", "status": "already sent", "order_id": "ord-1"}])
    assert alpaca.load_log(conn)[sid]["fill"]["price"] == 101.0
