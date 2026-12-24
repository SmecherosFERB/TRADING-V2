"""Your own books: every trade at the price you entered, and the profit of each year."""
import csv
import io
import sqlite3
from datetime import UTC, date, datetime

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from app import db
from app.api import create_app
from app.engine import money, mybook, tradebook
from app.scheduler import Runner
from app.store import BarStore


def placed(conn, key, symbol, market, qty, price, on):
    mybook.trades(conn)
    conn.execute("INSERT INTO my_portfolio_trades(batch, key, symbol, market, qty, price, traded_on, rebalance, paid_price, paid_qty)"
                 " VALUES (?,?,?,?,?,?,?,?,?,?)", (on, key, symbol, market, qty, price, on, on, price, qty))
    conn.commit()


@pytest.fixture
def conn(tmp_path):
    return db.connect(tmp_path / "trading.db")


def test_a_sale_is_measured_against_the_average_price_paid(conn):
    placed(conn, "core_book", "SPY", "stocks", 4, 500, "2025-11-03")
    placed(conn, "core_book", "SPY", "stocks", 4, 600, "2025-12-01")
    placed(conn, "core_book", "SPY", "stocks", -2, 650, "2025-12-15")
    placed(conn, "core_book", "SPY", "stocks", -6, 500, "2026-02-02")
    rows = tradebook.lines(conn)
    assert [t["profit"] for t in rows] == [None, None, 200, -300]
    assert tradebook.by_year(rows) == [{"year": 2026, "trades": 1, "stocks": -300, "crypto": 0}, {"year": 2025, "trades": 3, "stocks": 200, "crypto": 0}]


def test_dividends_and_splits_do_not_rewrite_what_you_paid(conn):
    placed(conn, "core_book", "SPY", "stocks", 10, 600, "2026-03-02")
    mybook.rescale(conn, "stocks", "SPY", 0.99, date(2026, 6, 19))          # a dividend
    mybook.rescale(conn, "stocks", "SPY", 0.5, date(2026, 7, 1))            # two shares for one
    placed(conn, "core_book", "SPY", "stocks", -10, 310, "2026-08-03")      # half of the twenty
    buy, sale = tradebook.lines(conn)
    assert (buy["units"], buy["price"], buy["amount"]) == (10, 600, 6000)
    assert sale["profit"] == 100                                            # 3,100 for shares that cost 3,000
    assert sum(mybook.realised(mybook.trades(conn)).values()) == pytest.approx(3100 - 10 * 600 * 0.99 / 2)      # the return has the dividend


def test_the_same_coin_in_two_portfolios_is_one_holding_at_your_broker(conn):
    placed(conn, "core_book", "BTC", "crypto", 0.1, 40000, "2026-01-05")
    placed(conn, "crypto_trend", "BTC", "crypto", 0.1, 60000, "2026-02-02")
    placed(conn, "crypto_trend", "BTC", "crypto", -0.1, 55000, "2026-03-02")
    assert tradebook.lines(conn)[-1]["profit"] == 500                       # the average is 50,000
    assert sum(mybook.realised(mybook.trades(conn)).values()) == pytest.approx(-500)


def test_signals_you_bought_are_in_the_file_too(conn):
    run = db.start_run(conn, "stocks", datetime(2026, 1, 5, tzinfo=UTC))
    assert run
    sig = {"id": None, "market": "stocks", "symbol": "ABC", "setup": "pullback", "stop": 90, "direction": "short"}
    pid = db.add_position(conn, sig, 100, 5, date(2026, 1, 5), None)
    db.rescale_open_positions(conn, "stocks", "ABC", 0.98)
    db.close_position(conn, pid, 80, date(2026, 1, 20))
    rows = tradebook.lines(conn)
    assert [(t["side"], t["price"], t["profit"]) for t in rows] == [("sell short", 100, None), ("buy back", 80, 100)]
    table = list(csv.reader(io.StringIO(tradebook.as_csv(rows))))
    assert table[0] == tradebook.COLUMNS and table[2] == ["2026-01-20", "ABC", "stocks", "Signal", "buy back", "5.0", "80.0", "400.0", "100.0"]


def test_trades_saved_by_an_older_version_get_the_price_they_have(tmp_path):
    with sqlite3.connect(tmp_path / "old.db") as c:
        c.execute("CREATE TABLE my_portfolio_trades(id INTEGER PRIMARY KEY, batch TEXT NOT NULL, key TEXT NOT NULL, symbol TEXT NOT NULL,"
                  " market TEXT NOT NULL, qty REAL NOT NULL, price REAL NOT NULL, traded_on TEXT NOT NULL, rebalance TEXT NOT NULL)")
        c.execute("INSERT INTO my_portfolio_trades VALUES (1, 'a', 'core_book', 'SPY', 'stocks', 3, 610, '2026-12-23', '2026-12-18')")
    assert tradebook.lines(db.connect(tmp_path / "old.db"))[0]["amount"] == 1830


def test_the_account_counts_the_part_that_was_sold(tmp_path):
    client = TestClient(create_app(tmp_path, start_scheduler=False, runner=Runner(lambda m: None)))
    conn, store = db.connect(tmp_path / "trading.db"), BarStore(tmp_path / "bars")
    idx = pd.bdate_range(end="2026-12-22", periods=4, name="date")
    store.save("stocks", "SPY", pd.DataFrame({k: [600.0, 610, 620, 630] for k in ("open", "high", "low", "close")} | {"volume": 1e6}, index=idx))
    placed(conn, "core_book", "SPY", "stocks", 5, 600, "2026-12-17")
    placed(conn, "core_book", "SPY", "stocks", -1, 620, "2026-12-21")
    d = client.get("/api/account/equity").json()
    assert d["realized_pnl"] == 20 and d["open_pnl"] == 4 * 30 and d["total_pnl"] == 140
    got = client.get("/api/account/trades").json()
    assert got["years"] == [{"year": 2026, "trades": 2, "stocks": 20, "crypto": 0}] and got["trades"][0]["side"] == "sell"
    r = client.get("/api/account/trades.csv")
    assert "my-trades.csv" in r.headers["content-disposition"] and r.text.count("\n") == 3
    placed(conn, "core_book", "SPY", "stocks", -4, 630, "2026-12-22")            # and then all of it: still counted once
    d = client.get("/api/account/equity").json()
    assert (d["realized_pnl"], d["open_pnl"], d["positions_open"]) == (140, 0, 0)


def test_money_entered_after_the_last_trades_waits_for_the_next_check(conn):
    assert money.since_last_trades(conn) == 0
    money.add(conn, date(2026, 12, 1), 700)
    placed(conn, "core_book", "SPY", "stocks", 1, 600, datetime.now(UTC).isoformat())
    assert money.since_last_trades(conn) == 0                               # already in the list you traded
    money.add(conn, date(2026, 12, 20), 5000)
    assert money.since_last_trades(conn) == 5000
