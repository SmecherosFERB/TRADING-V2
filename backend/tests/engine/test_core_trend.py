import numpy as np
import pandas as pd
import pytest

from app.engine.core_trend import (
    backtest,
    current_targets,
    perf_stats,
    target_weights,
    trend_fraction,
)


def series(values, start="2020-01-01"):
    return pd.Series(values, index=pd.date_range(start, periods=len(values), freq="D"), dtype=float)


def test_trend_fraction_counts_positive_horizons():
    up = series(np.linspace(100, 200, 200))
    assert trend_fraction(up, (20, 60, 125)).iloc[-1] == 1.0
    down = series(np.linspace(200, 100, 200))
    assert trend_fraction(down, (20, 60, 125)).iloc[-1] == 0.0
    mixed = series(list(np.linspace(100, 200, 170)) + list(np.linspace(200, 195, 30)))   # long up, last month slightly down
    assert trend_fraction(mixed, (20, 60, 125)).iloc[-1] == pytest.approx(2 / 3)
    assert np.isnan(trend_fraction(up, (20, 60, 125)).iloc[100])                   # not enough history yet


def test_weights_scale_down_volatile_coins_and_split_the_budget():
    rng = np.random.default_rng(1)
    calm = series(100 * np.exp(np.cumsum(0.003 + rng.normal(0, 0.01, 300))))     # ~19% yearly vol, trending up
    wild = series(100 * np.exp(np.cumsum(0.003 + rng.normal(0, 0.06, 300))))     # ~115% yearly vol
    w = target_weights({"A": calm, "B": wild}, horizons=(20, 60, 125), vol_target=0.5, vol_window=60)
    last = w.iloc[-1]
    assert last["A"] <= 0.5 + 1e-9 and last["B"] < last["A"]                       # each coin at most half the budget
    assert w.sum(axis=1).max() <= 1.0 + 1e-9


def test_backtest_trades_next_close_with_costs_and_band():
    px = series([100, 100, 110, 121, 121])
    targets = pd.DataFrame({"A": [0.0, 1.0, 1.0, 1.0, 1.0]}, index=px.index)
    eq, trades = backtest({"A": px}, targets, cost=0.01, band=0.10)
    # target seen at the close of day 1 → bought at the close of day 2 (110): day 3 earns +10%, minus 1% cost
    assert trades == 1
    assert eq.iloc[2] == pytest.approx(0.99)            # cost paid at the day-2 close
    assert eq.iloc[3] == pytest.approx(0.99 * 1.10)
    small = pd.DataFrame({"A": [0.0, 0.05, 0.05, 0.05, 0.05]}, index=px.index)
    assert backtest({"A": px}, small, cost=0.01, band=0.10)[1] == 0                 # inside the band: no trade


def test_perf_stats():
    eq = series([1.0, 1.1, 0.99, 1.2])
    s = perf_stats(eq, periods=365)
    assert s["max_drawdown"] == pytest.approx(0.99 / 1.1 - 1)
    assert s["cagr"] > 0 and s["sharpe"] is not None


def test_current_targets_report_votes_vol_and_weight():
    up = series(np.linspace(100, 300, 300))
    out = current_targets({"BTC": up, "ETH": up * 0.1})
    assert out["BTC"]["votes"] == [True, True, True] and 0 < out["BTC"]["weight"] <= 0.5
    assert out["BTC"]["as_of"] == "2020-10-26"


def test_a_hurdle_turns_a_small_gain_below_cash_into_a_down_vote():
    up5 = series(np.linspace(100, 105, 300))
    cash6 = series(np.linspace(100, 106, 300))
    assert trend_fraction(up5, (20, 60, 125)).iloc[-1] == 1.0
    assert trend_fraction(up5, (20, 60, 125), hurdle=cash6).iloc[-1] == 0.0


def test_cash_earns_the_cash_return_in_the_backtest():
    px = series([100.0] * 5)
    cash = series([100.0, 101.0, 102.01, 103.03, 104.06])
    targets = pd.DataFrame({"A": [0.0] * 5}, index=px.index)
    eq, trades = backtest({"A": px}, targets, cost=0.0, cash=cash)
    assert trades == 0 and eq.iloc[-1] == pytest.approx(1.0406, rel=1e-3)


def test_market_configs():
    from app.engine.core_trend import CONFIG

    assert CONFIG["crypto"]["assets"] == ("BTC", "ETH") and CONFIG["crypto"]["periods"] == 365
    assert CONFIG["stocks"]["assets"] == ("SPY", "QQQ") and CONFIG["stocks"]["hurdle"] == "BIL"
    assert CONFIG["stocks"]["horizons"] == (63, 126, 252) and CONFIG["stocks"]["vol_target"] == 0.15
