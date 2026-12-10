"""Live tracking of the portfolio strategies: each rebalance decision is saved the day it is made and never rewritten;
results are marked to market from the next close after it (no past prices)."""
from datetime import date

import numpy as np
import pandas as pd
import pytest

from app import db
from app.config import set_overrides
from app.engine import portfolio_track as pt
from app.store import BarStore


def save(store, market, sym, close, end="2024-12-04", freq="B"):
    idx = pd.date_range(end=end, periods=len(close), freq=freq, name="date")
    store.save(market, sym, pd.DataFrame({"open": close, "high": close, "low": close, "close": close, "volume": 1e7},
                                         index=idx))


@pytest.fixture
def world(tmp_path):
    store, conn = BarStore(tmp_path / "bars"), db.connect(tmp_path / "t.db")
    n = 320
    save(store, "stocks", "SPY", np.linspace(400, 600, n))
    save(store, "stocks", "AAA", np.linspace(50, 150, n))
    save(store, "stocks", "BBB", np.linspace(50, 60, n))
    save(store, "stocks", "TLT", np.linspace(100, 120, n))
    set_overrides({"strategies.momentum_portfolio.stocks.holdings": 1, "strategies.momentum_portfolio.markets.crypto": False})
    return store, conn


def test_the_decision_of_the_last_completed_period_is_saved_once(world):
    store, conn = world
    added = pt.record_decisions(conn, store, "stocks", date(2024, 12, 4))
    assert {r["key"] for r in added} == {"momentum_portfolio:stocks", "trend_portfolio"}
    rows = db.portfolio_decisions(conn, "momentum_portfolio:stocks")
    assert rows[0]["period_end"] == "2024-11-29" and rows[0]["decided_on"] == "2024-12-04"
    assert rows[0]["weights"] == {"AAA": 1.0}
    assert pt.record_decisions(conn, store, "stocks", date(2024, 12, 5)) == []         # same period: nothing new


def test_a_saved_decision_is_never_rewritten_when_settings_change(world):
    store, conn = world
    pt.record_decisions(conn, store, "stocks", date(2024, 12, 4))
    set_overrides({"strategies.momentum_portfolio.stocks.holdings": 2, "strategies.momentum_portfolio.markets.crypto": False})
    pt.record_decisions(conn, store, "stocks", date(2024, 12, 5))
    assert db.portfolio_decisions(conn, "momentum_portfolio:stocks")[0]["weights"] == {"AAA": 1.0}


def test_results_start_at_the_close_after_the_decision(world):
    store, conn = world
    pt.record_decisions(conn, store, "stocks", date(2024, 12, 4))
    # the following days: AAA +10% after the decision, SPY flat
    n = 320
    save(store, "stocks", "AAA", list(np.linspace(50, 150, n)) + [150, 165, 165], end="2024-12-09")
    save(store, "stocks", "SPY", list(np.linspace(400, 600, n)) + [600, 600, 600], end="2024-12-09")
    t = pt.track(conn, store)["momentum_portfolio:stocks"]
    assert t["started_on"] == "2024-12-04" and t["decisions"] == 1
    # bought at Dec 5's close (150, the day after the decision), so the +10% to 165 counts — Dec 4's price doesn't
    assert t["total_return"] == pytest.approx(0.10 * (1 - 0) - 0.001, abs=0.002)
    assert t["benchmark_return"] == pytest.approx(0.0) and t["benchmark"] == "SPY"
    assert t["verdict"] == "too_early" and t["points"][0]["value"] == pytest.approx(1.0)


def test_nothing_tracked_yet(world):
    store, conn = world
    t = pt.track(conn, store)["trend_portfolio"]
    assert t["started_on"] is None and t["points"] == []
