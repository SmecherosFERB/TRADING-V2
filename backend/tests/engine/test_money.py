"""Money added and withdrawn: never a profit or a loss, and the same dates and amounts in SPY to compare with."""
import sqlite3
from datetime import UTC, date, datetime, timedelta

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from app import db
from app.api import create_app
from app.engine import money
from app.engine.account import account_curve
from app.scheduler import Runner
from app.store import BarStore


def closes(start, *values):
    return pd.Series([float(v) for v in values], index=pd.bdate_range(start, periods=len(values)).date)


def pos(opened, entry, qty, pid=1):
    return {"id": pid, "market": "stocks", "opened_at": opened, "entry": entry, "qty": qty, "status": "open", "direction": "long"}


def test_money_added_moves_the_value_but_is_not_profit():
    # Mon 2 … Thu 5 November: 10 shares at 100 in a $1,000 account; $1,000 added on Wednesday; $2,000 was put in altogether
    c = account_curve([pos("2026-11-02", 100, 10)], {1: closes("2026-11-02", 100, 110, 110, 121)}, 2000, flows=[(date(2026, 11, 4), 1000)])
    assert [p["v"] for p in c["points"]] == [1000, 1100, 2100, 2210]
    assert c["change_day"] == 110 and c["change_day_pct"] == pytest.approx(110 / 2100 * 100)
    assert c["total_pnl"] == 210 and c["added"] == 1000
    assert c["total_pct"] == pytest.approx((1.1 * (2210 / 2100) - 1) * 100)            # what each dollar made while it was there


def test_the_day_of_a_payment_shows_only_what_prices_did():
    c = account_curve([pos("2026-11-02", 100, 10)], {1: closes("2026-11-02", 100, 110, 121)}, 500, flows=[(date(2026, 11, 4), -500)])
    assert [p["v"] for p in c["points"]] == [1000, 1100, 710]
    assert c["change_day"] == 110 and c["change_day_pct"] == pytest.approx(110 / 600 * 100)


def test_money_moved_on_a_day_without_prices_counts_from_that_day():
    c = account_curve([pos("2026-11-02", 100, 10)], {1: closes("2026-11-02", 100, 110)}, 1500, flows=[(date(2026, 11, 7), 500)])
    assert c["points"][-1] == {"d": "2026-11-07", "v": 1600} and c["change_day"] == 0


def test_money_added_before_the_first_trade_is_part_of_the_start():
    c = account_curve([pos("2026-11-02", 100, 10)], {1: closes("2026-11-02", 100, 110)}, 2000, flows=[(date(2026, 10, 1), 1000)])
    assert [p["v"] for p in c["points"]] == [2000, 2100] and c["total_pct"] == pytest.approx(5)


def test_the_same_money_in_spy():
    points = [{"d": d, "v": 0} for d in ("2026-11-03", "2026-11-04", "2026-11-05", "2026-11-07")]
    spy = closes("2026-11-02", 100, 110, 121, 121)                                        # Mon … Thu
    got = money.in_spy(points, 1000, [(date(2026, 11, 5), 1210)], spy)
    assert got["points"] == [1100, 1210, 2420, 2420]                                        # without opening prices: at the close before
    assert got["value"] == 2420 and got["return_pct"] == pytest.approx(21)
    middle = money.in_spy(points, 1050, [], spy, closes("2026-11-02", 100, 100, 110, 121))       # Tuesday opened at 100, closed at 110
    assert middle["points"][0] == 1100 and middle["return_pct"] == pytest.approx((121 / 105 - 1) * 100)
    assert money.in_spy(points, 1000, [], closes("2026-11-04", 100)) is None                # no price from before the start
    assert money.in_spy([], 1000, [], spy) is None
    assert money.in_spy([{"d": "2026-12-24", "v": 0}], 1000, [], spy) is None              # prices too old to compare with


@pytest.fixture
def app(tmp_path):
    c = TestClient(create_app(tmp_path, start_scheduler=False, runner=Runner(lambda m: None)))
    c.put("/api/settings", json={"capital": 10000})
    return c, tmp_path


def test_adding_and_taking_back_keeps_the_capital_right(app):
    c, _ = app
    today = datetime.now(UTC).date()
    got = c.post("/api/account/money", json={"on": today.isoformat(), "amount": 500}).json()
    assert got["capital"] == 10500 and c.get("/api/settings").json()["capital"] == 10500
    c.post("/api/account/money", json={"on": (today - timedelta(days=3)).isoformat(), "amount": -200})
    rows = c.get("/api/account/equity").json()["money"]
    assert [r["amount"] for r in rows] == [500, -200]                                      # newest first
    assert c.delete(f"/api/account/money/{rows[0]['id']}").json()["capital"] == 9800
    assert c.delete(f"/api/account/money/{rows[0]['id']}").status_code == 404                # a second click changes nothing
    assert c.get("/api/settings").json()["capital"] == 9800


def test_what_cannot_be_right_is_refused(app):
    c, _ = app
    today = datetime.now(UTC).date()
    for on, amount, why in ((today + timedelta(days=3), 100, "future"), (today, 0, "amount"), (today, -10000, "put in")):
        r = c.post("/api/account/money", json={"on": on.isoformat(), "amount": amount})
        assert r.status_code == 422 and why in str(r.json()["detail"]), r.json()
    assert c.get("/api/settings").json()["capital"] == 10000


def test_a_deposit_can_be_taken_back_only_while_money_is_left(app):
    c, _ = app
    today = datetime.now(UTC).date().isoformat()
    c.post("/api/account/money", json={"on": today, "amount": 5000})
    c.post("/api/account/money", json={"on": today, "amount": -12000})
    first = c.get("/api/account/equity").json()["money"][-1]
    assert first["amount"] == 5000 and c.delete(f"/api/account/money/{first['id']}").status_code == 422
    assert c.get("/api/settings").json()["capital"] == 3000


def test_the_account_page_gets_both(app):
    c, path = app
    store, conn = BarStore(path / "bars"), db.connect(path / "trading.db")
    day = pd.Timestamp(datetime.now(UTC).date())
    idx = pd.date_range(end=day, periods=6, name="date")
    f = pd.DataFrame({k: [100.0, 100, 101, 102, 103, 110] for k in ("open", "high", "low", "close")} | {"volume": 1e6}, index=idx)
    store.save("stocks", "SPY", f)
    from app.engine import mybook
    mybook.trades(conn)
    conn.execute("INSERT INTO my_portfolio_trades(batch, key, symbol, market, qty, price, traded_on, rebalance) VALUES ('a','core_book','SPY','stocks',10,100,?,'x')",
                 (idx[1].date().isoformat(),))
    conn.commit()
    c.post("/api/account/money", json={"on": idx[3].date().isoformat(), "amount": 1000})
    d = c.get("/api/account/equity").json()
    assert d["value"] == 11100 and d["total_pnl"] == 100 and d["added"] == 1000 and d["capital"] == 11000
    assert d["spy"]["value"] == pytest.approx(10000 * 1.1 + 1000 * 110 / 102, abs=0.01) and len(d["spy"]["points"]) == len(d["points"])


def test_a_payment_and_the_capital_are_saved_together_or_not_at_all(tmp_path, monkeypatch):
    conn = db.connect(tmp_path / "t.db")
    before = db.get_settings(conn)["capital"]

    def broken(*_a):
        raise OSError("disk full")

    monkeypatch.setattr(db, "put_settings", broken)
    with pytest.raises(OSError):
        money.add(conn, date(2026, 12, 1), 500)
    assert money.rows(conn) == [] and db.get_settings(conn)["capital"] == before

    monkeypatch.undo()
    conn.execute("CREATE TRIGGER full BEFORE INSERT ON account_money BEGIN SELECT RAISE(ABORT, 'disk full'); END")
    with pytest.raises(sqlite3.Error):
        money.add(conn, date(2026, 12, 1), 500)
    assert db.get_settings(conn)["capital"] == before


def test_the_account_in_your_own_currency_splits_off_the_dollar():
    rate = pd.Series([4.0, 4.4, 5.0], index=[date(2026, 11, 2), date(2026, 11, 10), date(2026, 12, 24)])
    got = money.in_currency("RON", 2310.0, 10.0, date(2026, 11, 3), 1000.0, [(date(2026, 11, 12), 1100.0)], rate)
    assert got["value"] == 11550 and got["profit"] == pytest.approx(11550 - 4000 - 4840)       # each payment at its own day's rate
    assert got["dollar_pct"] == pytest.approx(25) and got["return_pct"] == pytest.approx(37.5) and got["rate_on"] == "2026-12-24"
    assert "profit" not in money.in_currency("RON", 1000.0, 0.0, None, 1000.0, [], rate)
    assert money.in_currency("RON", 1000.0, 0.0, None, 1000.0, [], None) is None


def test_the_last_week_next_to_spy_leaves_payments_out():
    from app.engine.account_now import last_week
    days = [f"2026-12-{d:02}" for d in range(1, 16)]
    d = {"points": [{"d": x, "v": 1000.0} for x in days[:-1]] + [{"d": days[-1], "v": 2100.0}], "money": [{"on": "2026-12-10", "amount": 1000}],
         "spy": {"points": [1000.0] * 14 + [1900.0]}}
    got = last_week(d)
    assert got["from"] == "2026-12-08" and got["account"] == pytest.approx(5) and got["spy"] == pytest.approx(-5)
    assert last_week({**d, "points": d["points"][:1]}) is None and last_week({**d, "spy": None}) is None


def test_the_same_money_following_the_plan():
    points = [{"d": d, "v": 0} for d in ("2026-11-03", "2026-11-04", "2026-11-05")]
    plan = pd.Series([1.0, 1.0, 1.1, 1.21], index=pd.date_range("2026-11-02", periods=4))
    got = money.in_plan(points, 1000, [(date(2026, 11, 4), 100)], plan)
    assert got["value"] == pytest.approx(1210 + 110) and got["return_pct"] == pytest.approx(21)
    assert money.in_plan(points, 1000, [], plan.iloc[2:])["value"] == pytest.approx(1210)             # its record starts two days later
    late = pd.Series([1.0], index=[pd.Timestamp("2026-11-20")])
    assert money.in_plan(points, 1000, [], late) is None and money.in_plan(points, 1000, [], late[:0]) is None
