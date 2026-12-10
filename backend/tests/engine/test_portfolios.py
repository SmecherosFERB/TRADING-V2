"""Portfolio strategies: momentum (cross-sectional) and multi-asset trend (design 2026-12-10)."""
import numpy as np
import pandas as pd
import pytest

from app.engine import portfolios as pf


def series(values, start="2020-01-01", freq="B"):
    return pd.Series(np.asarray(values, float), index=pd.date_range(start, periods=len(values), freq=freq))


def test_rebalance_days_are_the_last_trading_day_of_each_month_or_week():
    idx = pd.date_range("2024-01-01", "2024-03-31", freq="B")
    assert [d.strftime("%m-%d") for d in pf.rebalance_days(idx, "monthly")] == ["01-31", "02-29", "03-29"]
    w = pf.rebalance_days(pd.date_range("2024-01-01", "2024-01-21", freq="D"), "weekly")
    assert [d.strftime("%a %d") for d in w] == ["Sun 07", "Sun 14", "Sun 21"]


def test_momentum_ranks_by_return_over_the_lookback_skipping_the_last_days():
    n = 300
    closes = {"UP": series(np.linspace(50, 150, n)), "FLAT": series([100] * n), "DOWN": series(np.linspace(150, 50, n)),
              "LATE": series([100] * (n - 10) + [200] * 10)}           # all its gain is in the skipped days
    day = closes["UP"].index[-1]
    picks = pf.momentum_picks(closes, day, lookback=252, skip=21, holdings=2)
    assert [s for s, _ in picks] == ["UP", "FLAT"] or [s for s, _ in picks] == ["UP", "LATE"]
    assert picks[0][0] == "UP" and "DOWN" not in [s for s, _ in picks]
    assert pf.momentum_picks({"NEW": series([1] * 100)}, day, 252, 21, 5) == []   # too little history


def test_market_filter_moves_the_momentum_portfolio_to_cash():
    n = 400
    up = {"A": series(np.linspace(50, 150, n)), "B": series(np.linspace(50, 120, n))}
    bear = series(list(np.linspace(100, 200, 300)) + list(np.linspace(200, 120, 100)))   # under its SMA200 at the end
    days = pf.rebalance_days(up["A"].index, "monthly")
    sched = pf.momentum_schedule(up, bear, days, lookback=252, skip=21, holdings=1, market_filter=True)
    assert sched[days[-1]] == {}                                          # cash
    sched = pf.momentum_schedule(up, bear, days, lookback=252, skip=21, holdings=1, market_filter=False)
    assert sched[days[-1]] == {"A": 1.0}


def test_trend_holds_an_asset_only_above_its_average_with_equal_shares():
    n = 300
    closes = {"UP": series(np.linspace(50, 150, n)), "DOWN": series(np.linspace(150, 50, n)),
              "YOUNG": series([np.nan] * 250 + list(np.linspace(10, 20, 50)))}   # not enough history yet: not counted
    days = pf.rebalance_days(closes["UP"].index, "monthly")
    w = pf.trend_schedule(closes, days, sma_days=200)[days[-1]]
    assert w == {"UP": 0.5}                                               # DOWN's half stays in cash


def test_run_schedule_trades_the_day_after_the_decision_with_costs():
    a = series([100, 100, 110, 121, 121])                                  # +10% on day 2 and day 3
    days = list(a.index)
    eq, turnover = pf.run_schedule({"A": a}, {days[1]: {"A": 1.0}}, cost=0.0)
    assert eq.iloc[1] == pytest.approx(1.0) and eq.iloc[2] == pytest.approx(1.0)  # bought at day 2's close
    assert eq.iloc[3] == pytest.approx(1.1) and turnover == pytest.approx(1.0)
    eq2, _ = pf.run_schedule({"A": a}, {days[1]: {"A": 1.0}}, cost=0.01)
    assert eq2.iloc[-1] == pytest.approx(1.1 * 0.99)


def test_equal_weight_universe_is_the_fair_benchmark():
    closes = {"A": series(np.linspace(100, 200, 300)), "B": series(np.linspace(100, 100, 300))}
    days = pf.rebalance_days(closes["A"].index, "monthly")
    sched = pf.equal_weight_schedule(closes, days, min_history=252)
    assert sched[days[-1]] == {"A": 0.5, "B": 0.5}


def test_period_stats_split_older_and_recent():
    eq = series(np.linspace(1, 2, 1000))
    st = pf.split_stats(eq, pd.Timestamp(eq.index[600]))
    assert st["older"]["cagr"] > 0 and st["recent"]["cagr"] > 0 and st["all"]["max_drawdown"] == 0


def test_today_uses_the_last_completed_month_not_the_unfinished_one():
    idx = pd.date_range("2024-01-01", "2024-12-04", freq="B")              # December has only begun
    up = series(np.linspace(50, 150, len(idx)), start="2024-01-01")
    closes = {"A": up, "B": series(np.linspace(50, 120, len(idx)), start="2024-01-01")}
    p = {"capital_pct": 20, "holdings": 1, "lookback_days": 100, "skip_days": 0, "rebalance": "monthly", "market_filter": False}
    now = pf.momentum_now(closes, up, p, 10000)
    assert now["rebalanced_on"] == "2024-11-29" and now["next_rebalance"] == "2024-12-31"
    assert now["holdings"][0]["symbol"] == "A" and now["holdings"][0]["amount"] == 2000


def test_trend_today_uses_the_last_completed_month_too():
    closes = {"UP": series(np.linspace(50, 150, 240), start="2024-01-01"),                     # ends 2024-11-29
              "COIN": series(np.linspace(10, 30, 340), start="2024-01-01", freq="D")}          # ends 2024-12-05
    now = pf.trend_now(closes, {"capital_pct": 30, "sma_days": 200}, 10000)
    assert now["rebalanced_on"] == "2024-11-30" and now["next_rebalance"] == "2024-12-31"
