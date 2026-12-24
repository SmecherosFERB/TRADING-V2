"""Portfolio strategies: momentum (cross-sectional) and the fast crypto trend."""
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


def test_a_live_holding_is_kept_while_it_ranks_within_the_buffer():
    idx = pd.date_range("2024-01-01", "2024-12-04", freq="B")
    n = len(idx)
    first = pd.Series(np.linspace(100, 200, n), idx)
    rival = pd.Series(np.r_[np.linspace(100, 150, n - 30), np.linspace(152, 230, 30)], idx)      # overtakes in November
    p = {"capital_pct": 20, "holdings": 1, "lookback_days": 100, "skip_days": 0, "rebalance": "monthly", "market_filter": False}
    held = lambda buffer: [h["symbol"] for h in pf.momentum_now({"A": first, "B": rival}, first, {**p, "hold_buffer": buffer}, 10000)["holdings"]]  # noqa: E731
    assert held(0) == ["B"] and held(1) == ["A"]


def test_the_no_trade_band_never_borrows_money():
    ix = pd.bdate_range("2024-01-01", periods=5)
    closes = {"A": pd.Series([100, 100, 118, 118, 236.0], ix), "B": pd.Series([100.0] * 5, ix)}
    eq, _ = pf.run_schedule(closes, {ix[0]: {"A": 0.5, "B": 0.5}, ix[2]: {"A": 0.5, "B": 0.5}}, cost=0.0, band=0.2)
    assert eq.iloc[-1] <= 2 * eq.iloc[-2]
    solo = {"A": closes["A"], "B": closes["B"]}
    eq, _ = pf.run_schedule(solo, {ix[0]: {"A": 0.5}, ix[2]: {"A": 0.5, "B": 0.5}}, cost=0.0, band=0.2)
    drift = 0.59 / 1.09                                                     # A drifted to 54%: kept, then scaled to fit
    assert eq.iloc[-1] / eq.iloc[-2] == pytest.approx(1 + drift / (drift + 0.5))


# --- volatility brake and fast crypto trend (design 2026-12-11) --------------------------------------------------
def wiggle(n, daily_sd, seed, drift=0.001, start="2020-01-01", freq="B"):
    r = np.random.default_rng(seed).normal(drift, daily_sd, n)
    return series(100 * np.cumprod(1 + r), start=start, freq=freq)


def test_vol_scale_cuts_exposure_only_when_the_basket_is_wilder_than_the_target():
    calm, wild = wiggle(300, 0.005, 1), wiggle(300, 0.04, 2)          # ≈ 8% and ≈ 63% a year
    day = calm.index[-1]
    assert pf.vol_scale({"C": calm}, ["C"], day, lookback=126, per_year=252, target=0.16) == 1.0
    s = pf.vol_scale({"W": wild}, ["W"], day, lookback=126, per_year=252, target=0.16)
    vol = wild.pct_change().iloc[-126:].std() * np.sqrt(252)
    assert s == pytest.approx(0.16 / vol, rel=1e-6) and 0.15 < s < 0.4
    assert pf.vol_scale({"W": wild}, ["W"], day, 126, 252, target=0) == 1.0        # 0 = brake off
    assert pf.vol_scale({"W": wild}, [], day, 126, 252, target=0.16) == 1.0        # nothing held
    assert pf.vol_scale({"N": wild.iloc[:50]}, ["N"], wild.index[49], 126, 252, 0.16) == 1.0   # too little history


def test_momentum_schedule_with_the_brake_scales_every_pick_by_the_same_factor():
    n = 400
    closes = {"A": wiggle(n, 0.04, 3, drift=0.004), "B": wiggle(n, 0.04, 4, drift=0.003)}
    days = pf.rebalance_days(closes["A"].index, "monthly")[-3:]
    off = pf.momentum_schedule(closes, None, days, 252, 21, 2, market_filter=False)
    on = pf.momentum_schedule(closes, None, days, 252, 21, 2, market_filter=False, vol_target=0.16,
                              vol_lookback=126, per_year=252)
    d = days[-1]
    assert set(on[d]) == set(off[d]) and sum(off[d].values()) == pytest.approx(1.0)
    k = sum(on[d].values())
    assert 0 < k < 1 and all(on[d][s] == pytest.approx(off[d][s] * k) for s in on[d])


def test_crypto_trend_holds_each_coin_only_while_its_lookback_return_is_positive():
    n = 120
    up = series(np.linspace(100, 200, n), freq="D")
    down = series(np.linspace(200, 100, n), freq="D")
    days = pf.rebalance_days(up.index, "weekly")
    sched = pf.crypto_trend_schedule({"BTC": up, "ETH": down}, days, lookback=28)
    assert sched[days[-1]] == {"BTC": 0.5}                               # ETH's share is cash
    assert sched[days[0]] == {}                                          # not 28 days of history yet


def test_crypto_trend_today_lists_each_coin_and_uses_the_last_completed_week():
    n = 100
    up = series(np.linspace(100, 200, n), start="2026-09-01", freq="D")   # ends Wed Dec 9, mid-week
    down = series(np.linspace(200, 100, n), start="2026-09-01", freq="D")
    now = pf.crypto_trend_now({"BTC": up, "ETH": down}, {"capital_pct": 10, "lookback_days": 28}, capital=20000)
    assert now["available"] and now["budget"] == 2000
    assert now["rebalanced_on"] == "2026-12-06" and now["next_rebalance"] == "2026-12-13"
    by = {a["symbol"]: a for a in now["assets"]}
    assert by["BTC"]["held"] and by["BTC"]["amount"] == 1000 and not by["ETH"]["held"] and by["ETH"]["amount"] == 0
    assert by["BTC"]["return_now"] > 0 > by["ETH"]["return_now"]


def test_a_no_trade_band_leaves_small_drifts_alone_and_trades_less():
    import pandas as pd

    from app.engine import portfolios as pf

    idx = pd.bdate_range("2024-01-01", periods=60)
    a = pd.Series([100 * (1.002 ** i) for i in range(60)], index=idx)       # drifts up slowly
    b = pd.Series([100.0] * 60, index=idx)
    sched = {d: {"A": 0.5, "B": 0.5} for d in idx[::5]}
    _, full = pf.run_schedule({"A": a, "B": b}, sched, 0.001)
    _, banded = pf.run_schedule({"A": a, "B": b}, sched, 0.001, band=0.2)
    assert full > 1.01 and abs(banded - 1.0) < 1e-9                         # the first buy only: drifts stay within ±20%


def test_the_hold_buffer_keeps_a_holding_that_slipped_just_below_the_top():
    import pandas as pd

    from app.engine import portfolios as pf

    idx = pd.bdate_range("2024-01-01", periods=40)
    def mk(r1, r2):
        return pd.Series([100 * (1 + r1) ** i if i < 20 else 100 * (1 + r1) ** 19 * (1 + r2) ** (i - 19)
                          for i in range(40)], index=idx)

    closes = {"A": mk(0.010, 0.000), "B": mk(0.005, 0.006), "C": mk(0.0, 0.007)}   # A leads, then C passes it
    days = [idx[20], idx[39]]
    plain = pf.momentum_schedule(closes, None, days, 15, 0, 1)
    kept = pf.momentum_schedule(closes, None, days, 15, 0, 1, buffer=2)
    assert list(plain[idx[20]]) == ["A"] and list(plain[idx[39]]) != ["A"]
    assert list(kept[idx[39]]) == ["A"]                                     # still within the top 1 + 2


def test_the_years_before_the_first_decision_change_nothing():
    ix = pd.date_range("2020-01-01", periods=400, freq="D")
    a, b = pd.Series(range(100, 500), ix, dtype=float), pd.Series(range(900, 500, -1), ix, dtype=float)
    first, second = ix[350], ix[360]
    eq, turn = pf.run_schedule({"A": a, "B": b}, {first: {"A": 0.6, "B": 0.4}, second: {"A": 1.0}}, 0.001, band=0.2)
    short, turn2 = pf.run_schedule({"A": a[first:], "B": b[first:]}, {first: {"A": 0.6, "B": 0.4}, second: {"A": 1.0}}, 0.001, band=0.2)
    assert len(eq) == 400 and (eq[:first] == 1.0).all()
    pd.testing.assert_series_equal(eq[first:], short, check_freq=False)
    assert turn == turn2 > 1
    assert (pf.run_schedule({"A": a}, {}, 0.0)[0] == 1.0).all()
