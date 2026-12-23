"""Core book (design 2026-12-23): sleeves, the combination and the simulator."""
import numpy as np
import pandas as pd
import pytest

from app.engine.corebook import book, simulate, sleeves
from app.engine.corebook.indicators import rsi, trend_score


def frame(n=700, seed=4):
    rng = np.random.default_rng(seed)
    ix = pd.bdate_range("2020-01-01", periods=n)
    syms = [*sleeves.TREND_ASSETS, "QQQ"]
    vol = [0.04 if s in sleeves.COINS else 0.011 for s in syms]
    return pd.DataFrame(100 * np.cumprod(1 + rng.normal(0.0004, vol, (n, len(syms))), axis=0), ix, syms)


def test_no_sleeve_looks_ahead():
    px = frame()
    for name, f in sleeves.SLEEVES.items():
        full = f(px)
        for cut in range(300, 700, 37):
            day = sleeves.week_ends(px.index[:cut])[-2]            # a completed week
            past = f(px.loc[:day])
            np.testing.assert_allclose(past.loc[day], full.loc[day], err_msg=f"{name} {day}")


def test_weights_are_long_only_capped_and_never_above_the_sleeve():
    px = frame()
    for f in sleeves.SLEEVES.values():
        w = f(px)
        assert (w >= 0).all().all() and (w.sum(axis=1) <= 1 + 1e-9).all() and w.to_numpy().max() > 0
    assert sleeves.trend(px).to_numpy().max() <= 0.30 + 1e-12


def test_trend_drops_a_falling_asset_and_needs_a_year_of_data():
    ix = pd.bdate_range("2020-01-01", periods=400)
    px = pd.DataFrame({"SPY": np.linspace(100, 160, 400) + np.sin(np.arange(400)), "TLT": np.linspace(100, 60, 400),
                       "GLD": [np.nan] * 300 + list(np.linspace(100, 130, 100))}, ix)
    assert trend_score(px, (21, 252))["SPY"].isna().sum() == 252
    last = sleeves.trend(px).iloc[-1]
    assert last["SPY"] > 0 and last["TLT"] == 0 and last["GLD"] == 0


def test_equity_shrinks_in_a_storm_and_halves_below_the_average():
    ix = pd.bdate_range("2020-01-01", periods=300)
    calm = pd.Series(100 * np.cumprod(1 + np.where(np.arange(300) % 2, 0.004, -0.003)), ix)
    storm = calm.copy()
    storm.iloc[-30:] = storm.iloc[-31] * np.cumprod(1 + np.where(np.arange(30) % 2, 0.04, -0.045))
    assert sleeves.equity(calm.to_frame("SPY")).iloc[-1, 0] == 1.0
    assert sleeves.equity(storm.to_frame("SPY")).iloc[-1, 0] < 0.2


def test_dip_buys_a_sharp_fall_in_an_uptrend_and_sells_the_rebound():
    up = list(np.linspace(100, 150, 250))
    px = pd.DataFrame({"SPY": [*up, 148, 146, 144, 149, 152]}, pd.bdate_range("2020-01-01", periods=255))
    w = sleeves.dip(px)["SPY"]
    assert w.iloc[249] == 0 and w.iloc[252] == 0.5 and w.iloc[-1] == 0
    assert rsi(px, 2)["SPY"].iloc[252] < 10


def test_simulator_trades_the_next_close_charges_costs_and_pays_bills():
    ix = pd.bdate_range("2024-01-01", periods=4)
    px = pd.DataFrame({"A": [100.0, 110.0, 121.0, 121.0]}, ix)
    want = pd.DataFrame({"A": [1.0, 1.0, 0.0, 0.0]}, ix)
    r = simulate.simulate(px, want, {"A": 0.01}, pd.Series(0.001, ix))
    # day 1 (+10%) is missed: bought at its close; day 2 earns 10%; sold at day 3's close
    assert r.equity.iloc[1] == pytest.approx(1.001 ** 2 * 0.99)
    assert r.equity.iloc[2] == pytest.approx(1.001 ** 2 * 0.99 * 1.10)
    assert r.equity.iloc[3] == pytest.approx(1.001 ** 2 * 0.99 * 1.10 * 0.99) and r.held.iloc[3, 0] == 0


def test_small_changes_are_left_alone_but_exits_always_trade():
    now = np.array([0.30, 0.02, 0.50])
    np.testing.assert_allclose(simulate.next_weights(now, np.array([0.31, 0.0, 0.40])), [0.30, 0.0, 0.40])


def test_dropped_sleeves_hand_their_share_to_the_others():
    s = book.shares_of(["trend", "equity"])
    assert s == {"trend": pytest.approx(0.625), "equity": pytest.approx(0.375)}
    w = book.targets(frame(), book.SHARES)
    assert (w.sum(axis=1) <= 1 + 1e-9).all() and "BIL" not in w
