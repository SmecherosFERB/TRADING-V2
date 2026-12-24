"""Core book (design 2026-12-23): sleeves, the combination and the simulator."""
import numpy as np
import pandas as pd
import pytest

from app.engine.corebook import book, live, simulate, sleeves
from app.engine.corebook.indicators import trend_score


def frame(n=700, seed=4):
    rng = np.random.default_rng(seed)
    ix = pd.bdate_range("2020-01-01", periods=n)
    syms = list(sleeves.TREND_ASSETS)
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


def test_simulator_trades_the_next_close_charges_costs_and_pays_bills():
    ix = pd.bdate_range("2024-01-01", periods=4)
    px = pd.DataFrame({"A": [100.0, 110.0, 121.0, 121.0]}, ix)
    want = pd.DataFrame({"A": [1.0, 1.0, 0.0, 0.0]}, ix)
    r = simulate.simulate(px, want, {"A": 0.01}, pd.Series(0.001, ix), checks=ix)
    # day 1 (+10%) is missed: bought at its close; day 2 earns 10%; sold at day 3's close
    assert r.equity.iloc[1] == pytest.approx(1.001 ** 2 * 0.99)
    assert r.equity.iloc[2] == pytest.approx(1.001 ** 2 * 0.99 * 1.10)
    assert r.equity.iloc[3] == pytest.approx(1.001 ** 2 * 0.99 * 1.10 * 0.99) and r.held.iloc[3, 0] == 0


def test_simulator_lets_holdings_drift_between_the_weekly_checks():
    """The app decides once a week; correcting drift every day in the simulation flattered the book by 0.4% a year (round 13)."""
    ix = pd.bdate_range("2024-01-01", periods=10)                     # Monday to the Friday of the week after
    px = pd.DataFrame({"A": 100 * 1.05 ** np.arange(10)}, ix)
    r = simulate.simulate(px, pd.DataFrame({"A": 0.5}, ix), {"A": 0.0}, pd.Series(0.0, ix))
    assert r.held["A"].iloc[:5].eq(0).all() and r.held["A"].iloc[5] == 0.5       # Friday's check, traded on Monday
    assert r.held["A"].iloc[6:].is_monotonic_increasing and r.held["A"].iloc[9] > 0.53 and (r.turnover.iloc[6:] == 0).all()


def test_small_changes_are_left_alone_but_entries_and_exits_always_trade():
    now = np.array([0.30, 0.02, 0.50, 0.0])
    np.testing.assert_allclose(simulate.next_weights(now, np.array([0.31, 0.0, 0.40, 0.01])), [0.30, 0.0, 0.40, 0.01])


def test_the_book_never_exceeds_its_budget_and_leaves_bills_out_of_the_risky_weights():
    w = book.targets(frame())
    assert (w.sum(axis=1) <= 1 + 1e-9).all() and "BIL" not in w and sum(book.SHARES.values()) == 1


# ---- live ------------------------------------------------------------------------------------------------------
def closes_until(day: str) -> dict:
    px = frame().set_axis(pd.bdate_range(end=day, periods=700))
    return {**{s: px[s] for s in px}, "BIL": pd.Series(np.linspace(90, 92, 700), px.index)}


def test_the_week_counts_at_fridays_close_not_before():
    thursday, friday = pd.Timestamp("2024-12-12"), pd.Timestamp("2024-12-13")
    assert live.decision_day(pd.bdate_range(end=thursday, periods=20)) == pd.Timestamp("2024-12-06")
    assert live.decision_day(pd.bdate_range(end=friday, periods=20)) == friday
    holy_thursday = pd.Timestamp("2024-03-28")                                    # Good Friday: the exchange is closed
    assert live.decision_day(pd.bdate_range(end=holy_thursday, periods=20)) == holy_thursday


def test_live_weights_are_the_backtests_and_the_rest_sits_in_bills():
    closes = closes_until("2024-12-11")
    day, w = live.weights_now(closes)
    want = book.targets(book.align(closes)).loc[day]
    assert day == pd.Timestamp("2024-12-06") and sum(w.values()) == pytest.approx(1)
    assert {s: x for s, x in w.items() if s != "BIL"} == pytest.approx(want[want > 0].to_dict())
    now = live.core_now(closes, capital_pct=30, capital=10000)
    assert now["budget"] == 3000 and now["rebalanced_on"] == "2024-12-06" and now["next_rebalance"] == "2024-12-13"
    assert sum(a["amount"] for a in now["assets"]) == pytest.approx(3000, abs=0.1) and now["assets"][-1]["symbol"] == "BIL"
    btc = next(a for a in now["assets"] if a["symbol"] == "BTC")
    assert btc["market"] == "crypto" and 0 <= btc["trend"] <= 1


def test_a_missing_etf_or_too_little_history_does_not_break_the_card():
    closes = closes_until("2024-12-11")
    del closes["GLD"], closes["BIL"]
    now = live.core_now(closes, 30, 10000)
    assert now["available"] and "GLD" not in [a["symbol"] for a in now["assets"]]
    assert live.core_now({s: c.iloc[-100:] for s, c in closes.items()}, 30, 10000) == {"available": False, "budget": 3000, "assets": []}
    assert live.weights_now({}) is None


@pytest.mark.parametrize(("decided", "expected"), [
    ("2026-12-18", "2026-12-24"),      # Friday the 25th is Christmas: the week ends on Thursday
    ("2026-12-24", "2026-12-31"),      # Friday the 1st is New Year's Day
    ("2026-12-04", "2026-12-11")])
def test_the_next_check_is_the_last_trading_day_of_next_week(decided, expected):
    assert live.next_check(pd.Timestamp(decided)) == pd.Timestamp(expected)


def test_what_the_app_holds_live_is_what_the_backtest_would_have_held():
    px = frame().assign(BIL=100.0)
    want = book.targets(px)
    for cut in range(300, 700, 23):
        day, held = live.weights_now({s: px[s].iloc[:cut] for s in px})          # only the prices known that day
        assert day <= px.index[cut - 1]
        for s in want.columns:
            assert held.get(s, 0.0) == pytest.approx(want.loc[day, s], abs=1e-12)
        assert sum(held.values()) == pytest.approx(1.0)


def test_a_part_can_always_stay_in_spy():
    closes = closes_until("2026-12-11")
    plan, half, all_ = (live.core_now(closes, 90, 10_000, market_pct=m) for m in (0, 50, 100))
    w = [{a["symbol"]: a["weight"] for a in x["assets"]} for x in (plan, half, all_)]
    for s in w[0]:
        assert w[1][s] == pytest.approx(w[0][s] / 2 + (0.5 if s == "SPY" else 0))
        assert w[2][s] == pytest.approx(1.0 if s == "SPY" else 0.0)
    assert sum(w[1].values()) == pytest.approx(1) and half["invested"] > plan["invested"]
    assert live.weights_now(closes, 50)[1]["SPY"] == pytest.approx(w[1]["SPY"])          # what is written down is what is shown


def test_the_drop_that_is_still_normal_grows_with_the_part_in_spy():
    from app.config import set_overrides
    from app.engine.health import worst_drops

    calm = worst_drops()["core_book"]
    set_overrides({"strategies.core_book.market_pct": 100})
    try:
        assert calm == pytest.approx(-0.182) and worst_drops()["core_book"] == pytest.approx(-0.552)
    finally:
        set_overrides({})
