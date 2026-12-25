"""A person who places every trade the app lists must end up with the result the app records: real decisions, real lists and
real confirmations, day by day over six weeks of made-up prices."""
from datetime import UTC, date, datetime, timedelta

import numpy as np
import pandas as pd
import pytest

from app import db
from app.config import set_overrides
from app.engine import mybook
from app.engine import portfolio_track as pt
from app.store import BarStore, _nyse

START, END = date(2026, 6, 1), date(2026, 7, 10)


class Past(BarStore):
    """Shows prices up to a day."""
    def __init__(self, bars):
        super().__init__("/nowhere")
        self.bars, self.cut = bars, {}

    def load(self, market, symbol):
        b = self.bars.get((market, symbol))
        return None if b is None else b[b.index <= pd.Timestamp(self.cut[market])]

    def path(self, market, symbol):
        class There:
            def exists(_):
                return (market, symbol) in self.bars
        return There()


@pytest.fixture(scope="module")
def prices():
    rng, out = np.random.default_rng(7), {}
    days = pd.DatetimeIndex(_nyse().schedule(start_date=START - timedelta(days=700), end_date=END).index, name="date")
    every = pd.date_range(days[0], days[-1], name="date")
    for market, syms in pt.core_symbols().items():
        for s in syms:
            idx = every if market == "crypto" else days
            vol = 0.0001 if s == "BIL" else 0.03 if market == "crypto" else rng.uniform(0.005, 0.014)
            c = 100 * np.exp(np.cumsum(rng.normal(0.0001 if s == "BIL" else rng.uniform(-0.0004, 0.0012), vol, len(idx))))
            out[(market, s)] = pd.DataFrame({"open": c, "high": c, "low": c, "close": c, "volume": 1e6}, index=idx)
    return out


@pytest.mark.parametrize(("whole", "rules", "trades"), [(False, "trend", 12), (True, "trend", 12), (False, "simple", 2), (True, "simple", 2)])
def test_following_the_list_gives_the_recorded_result(tmp_path, prices, whole, rules, trades):
    set_overrides({"account.whole_shares": whole, "strategies.core_book.rules": rules})
    store, conn = Past(prices), db.connect(tmp_path / "t.db")
    db.put_settings(conn, {"capital": 50_000})
    sessions = [d.date() for d in _nyse().schedule(start_date=START, end_date=END).index]
    mine, placed = {}, 0
    for d, following in zip(sessions, sessions[1:], strict=False):
        store.cut = {"stocks": d, "crypto": d - timedelta(days=1)}
        pt.record_decisions(conn, store, "stocks", d)
        mybook.decide(conn, store)
        for n in range((following - d).days):                         # the coins' runs until the next session
            store.cut["crypto"] = d + timedelta(days=n)
            pt.record_decisions(conn, store, "crypto", store.cut["crypto"])
            mybook.decide(conn, store)
        assert pt.waiting(store, datetime(following.year, following.month, following.day, 15, tzinfo=UTC)) == {}
        mine[pd.Timestamp(d)] = mybook.capital_now(conn, store)
        live = {k: {"price": float(prices[k]["close"][pd.Timestamp(following)]), "at": None} for k in mybook.wanted_symbols(conn, store)}
        if todo := mybook.orders(conn, store, live):
            assert {(o["market"], o["symbol"]) for o in todo} <= live.keys()
            placed += mybook.record(conn, store, [{**{f: o[f] for f in ("key", "symbol", "side", "qty")}, "price": o["price"]} for o in todo], following)
            assert mybook.orders(conn, store, live) == []             # nothing is asked twice
            store.cut = {"stocks": following, "crypto": following}
            assert sum(h["value"] for h in mybook.held_now(conn, store)) <= mybook.capital_now(conn, store) + 5       # and nothing on credit
    store.cut = {"stocks": sessions[-2], "crypto": sessions[-2]}
    total = list(mine.values())[-1] / 50_000 - 1
    record = pt.live_account(conn, store)
    assert placed > trades and record["days"] > 30
    assert total == pytest.approx(record["total_return"], abs=0.012)  # the record pays costs, and buys one close after the decision
    assert min(q for q in mybook.holdings(mybook.trades(conn)).values()) >= 0
    conn.close()
