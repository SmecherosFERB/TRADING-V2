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
def world(tmp_path, monkeypatch):
    monkeypatch.setattr(pt, "missing_prices", lambda *a: [])      # these worlds have only a few symbols
    store, conn = BarStore(tmp_path / "bars"), db.connect(tmp_path / "t.db")
    n = 320
    save(store, "stocks", "SPY", np.linspace(400, 600, n))
    save(store, "stocks", "AAA", np.linspace(50, 150, n))
    save(store, "stocks", "BBB", np.linspace(50, 60, n))
    save(store, "stocks", "TLT", np.linspace(100, 120, n))
    set_overrides({"strategies.momentum_portfolio.stocks.holdings": 1, "strategies.momentum_portfolio.markets.stocks": True, "strategies.momentum_portfolio.markets.crypto": False})
    return store, conn


def test_the_decision_of_the_last_completed_period_is_saved_once(world):
    store, conn = world
    added = pt.record_decisions(conn, store, "stocks", date(2024, 12, 4))
    assert {r["key"] for r in added} == {"momentum_portfolio:stocks", "core_book"}
    rows = db.portfolio_decisions(conn, "momentum_portfolio:stocks")
    assert rows[0]["period_end"] == "2024-11-29" and rows[0]["decided_on"] == "2024-12-04"
    assert rows[0]["weights"] == {"AAA": 1.0}
    assert pt.record_decisions(conn, store, "stocks", date(2024, 12, 5)) == []         # same period: nothing new


def test_a_saved_decision_is_never_rewritten_when_settings_change(world):
    store, conn = world
    pt.record_decisions(conn, store, "stocks", date(2024, 12, 4))
    set_overrides({"strategies.momentum_portfolio.stocks.holdings": 2, "strategies.momentum_portfolio.markets.stocks": True, "strategies.momentum_portfolio.markets.crypto": False})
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
    t = pt.track(conn, store)["core_book"]
    assert t["started_on"] is None and t["points"] == []


def test_the_fast_crypto_trend_is_tracked_from_the_crypto_run_against_buy_and_hold(tmp_path):
    store, conn = BarStore(tmp_path / "bars"), db.connect(tmp_path / "t.db")
    save(store, "crypto", "BTC", np.linspace(20000, 40000, 120), freq="D")
    save(store, "crypto", "ETH", np.linspace(3000, 1500, 120), freq="D")
    set_overrides({"strategies.momentum_portfolio.markets.stocks": True, "strategies.momentum_portfolio.markets.crypto": False})
    try:
        added = pt.record_decisions(conn, store, "crypto", date(2024, 12, 4))
        assert [r["key"] for r in added] == ["crypto_trend"]
        row = db.portfolio_decisions(conn, "crypto_trend")[0]
        assert row["weights"] == {"BTC": 0.5} and row["period_end"] == "2024-12-01"   # last completed week (Sun)
        assert row["settings"]["lookback_days"] == 28
        live = pt.track(conn, store)["crypto_trend"]
        assert live["benchmark"] == "equal-weight buy & hold" and live["decisions"] == 1
        set_overrides({"strategies.momentum_portfolio.markets.stocks": True, "strategies.momentum_portfolio.markets.crypto": False, "strategies.crypto_trend.enabled": False})
        assert pt.decision(store, "crypto_trend") is None
    finally:
        set_overrides({})


def test_the_momentum_decision_applies_the_volatility_brake(tmp_path):
    store = BarStore(tmp_path / "bars")
    rng = np.random.default_rng(5)
    save(store, "stocks", "SPY", np.linspace(400, 600, 320))
    save(store, "stocks", "WILD", 100 * np.cumprod(1 + rng.normal(0.003, 0.05, 320)))
    set_overrides({"strategies.momentum_portfolio.stocks.holdings": 1, "strategies.momentum_portfolio.stocks.vol_target_pct": 16,
                   "strategies.momentum_portfolio.markets.stocks": True, "strategies.momentum_portfolio.markets.crypto": False})
    try:
        _, w, settings = pt.decision(store, "momentum_portfolio:stocks")
        assert list(w) == ["WILD"] and 0 < w["WILD"] < 0.5 and settings["vol_target_pct"] == 16
    finally:
        set_overrides({})


def test_the_core_book_is_tracked_from_its_first_weekly_decision_next_to_spy(world):
    store, conn = world
    save(store, "stocks", "BIL", np.linspace(90, 92, 320))
    pt.record_decisions(conn, store, "stocks", date(2024, 12, 4))
    row = db.portfolio_decisions(conn, "core_book")[0]
    assert row["period_end"] == "2024-11-29" and sum(row["weights"].values()) == pytest.approx(1)
    assert {"SPY", "BIL"} <= set(row["weights"])
    for sym, top in (("SPY", 600), ("TLT", 120), ("BIL", 92)):
        save(store, "stocks", sym, [*np.linspace(top / 1.5, top, 320), top, top * 1.1], end="2024-12-06")
    live = pt.track(conn, store)["core_book"]
    assert live["benchmark"] == "SPY" and live["benchmark_return"] == pytest.approx(0.1)
    assert live["total_return"] == pytest.approx(0.1, abs=0.002)             # all it holds rose 10%, minus costs


def test_the_whole_account_is_judged_from_the_day_all_its_portfolios_had_started(world):
    store, conn = world
    for sym, top in (("SPY", 600), ("TLT", 120), ("BIL", 92)):
        save(store, "stocks", sym, [*np.linspace(top / 1.5, top, 320), top * 1.05, top * 1.05, top * 1.05 * 1.1], end="2024-12-09")
    for sym in ("BTC", "ETH"):
        save(store, "crypto", sym, [100.0] * 120, end="2024-12-09", freq="D")
    db.add_portfolio_decision(conn, "crypto_trend", "2024-12-01", "2024-12-04", {}, {"capital_pct": 10, "assets": ["BTC", "ETH"]})       # crypto a day
    db.add_portfolio_decision(conn, "core_book", "2024-11-29", "2024-12-05", {"SPY": 1.0}, {"capital_pct": 90, "assets": ["SPY"]})     # before stocks
    d = pt.live_account(conn, store)
    assert d["started_on"] == "2024-12-05"
    assert d["benchmark_return"] == pytest.approx(0.10)                      # not the 5% before the Core book had its first list
    assert d["total_return"] == pytest.approx(0.09, abs=0.002)
    db.add_portfolio_decision(conn, "momentum_portfolio:stocks", "2024-12-31", "2025-01-02", {}, {"capital_pct": 0})     # one added later moves nothing
    assert pt.live_account(conn, store)["started_on"] == "2024-12-05"
