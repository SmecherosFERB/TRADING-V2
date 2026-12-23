"""Crypto trend ensemble (new-edges program, 2026-12-23)."""
import numpy as np
import pandas as pd
import pytest

from app.engine.cryptobook import book, signals, simulate, universe

DAYS = pd.date_range("2024-01-01", periods=500)


def walk(seed, n=500, drift=0.001):
    return pd.Series(100 * np.cumprod(1 + np.random.default_rng(seed).normal(drift, 0.03, n)), DAYS[:n])


def test_a_model_enters_at_a_new_high_and_leaves_under_a_stop_that_only_rises():
    c = np.array([10, 9, 10, 11, 12, 13, 12.5, 12.2, 11.9, 11.0, 10.0, 9.0, 9.5])
    s = signals.donchian_state(c, 3)
    assert s[2] == 1                                     # the 3-day high
    assert s[5] == 1 and s[6] == 1                       # 12.5 is above the stop (12.0)
    assert s[8] == 0 and s[-1] == 0                      # 11.9 is under it; the later, lower middle doesn't bring it back


def test_signals_do_not_look_ahead():
    c = walk(1)
    full = signals.trend_strength(c)
    for cut in (120, 260, 400):
        pd.testing.assert_series_equal(signals.trend_strength(c.iloc[:cut]), full.iloc[:cut])


def test_the_universe_knows_only_the_past_and_forgets_dead_coins():
    closes = pd.DataFrame({"A": walk(1), "B": walk(2), "DEAD": walk(3)})
    closes.loc[DAYS[300]:, "DEAD"] = np.nan
    vol = pd.DataFrame({"A": 5e6, "B": 1e6, "DEAD": 9e6}, index=DAYS).where(closes.notna())
    ok = universe.eligible(closes, vol, top=2, min_days=90, min_volume=2e6)
    assert not ok.iloc[:89].any().any()                  # too young
    assert ok.loc[DAYS[200]].to_dict() == {"A": True, "B": False, "DEAD": True}
    assert ok.loc[DAYS[300]].to_dict() == {"A": True, "B": False, "DEAD": False}


def test_a_name_that_comes_back_after_a_halt_is_another_coin():
    df = pd.DataFrame({"close": [60.0, 0.00005, 8.87, 7.0]}, pd.to_datetime(["2022-05-12", "2022-05-13", "2022-05-31", "2022-06-01"]))
    assert [len(x) for x in universe.lives(df)] == [2, 2]


@pytest.mark.parametrize(("name", "ok"), [("BTC", True), ("JUP", True), ("LUNA#2", True), ("USDC", False), ("BTCUP", False),
                                          ("ETHBEAR", False), ("WBTC", False), ("PAXG", False), ("SYRUP", True)])
def test_only_real_coins(name, ok):
    assert universe.is_coin(name) is ok


def test_tokenised_shares_are_not_coins():
    assert not universe.is_coin("SPYB", pd.Timestamp("2026-07-07"))
    assert universe.is_coin("BNB", pd.Timestamp("2017-11-06"))


def test_weights_never_borrow_and_the_simulator_charges_costs_and_pays_bills():
    closes = pd.DataFrame({x: walk(i, drift=0.004) for i, x in enumerate("ABC")})
    s = book.strengths(closes)
    w = book.weights(s, book.vol_size(closes) * 10, closes.notna(), 3)
    assert w.sum(axis=1).max() <= 1 + 1e-9
    bills = pd.Series(0.0001, DAYS)
    free, paid = (simulate.simulate(closes, w, s, c, bills) for c in (0.0, 0.002))
    assert paid.equity.iloc[-1] < free.equity.iloc[-1]
    idle = simulate.simulate(closes, w * 0, s * 0, 0.002, bills)
    assert idle.equity.iloc[-1] == pytest.approx(1.0001 ** 499)


def test_a_decision_is_traded_at_the_next_close():
    closes = pd.DataFrame({"A": [100.0, 200.0, 400.0, 800.0]}, DAYS[:4])
    target = pd.DataFrame({"A": [1.0, 1.0, 1.0, 1.0]}, DAYS[:4])
    r = simulate.simulate(closes, target, target, 0.0, pd.Series(0.0, DAYS))
    assert r.equity.tolist() == [1.0, 1.0, 2.0, 4.0]     # decided on day 1, bought at 200
