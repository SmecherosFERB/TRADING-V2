from datetime import date

import numpy as np
import pandas as pd
import pytest

from app.engine.odds import monte_carlo, setup_stats, simulate_from_levels, symbol_history
from tests.engine.setups.helpers import random_walk


def bars(rows, start="2026-01-05"):
    """rows: list of (open, high, low, close)."""
    idx = pd.date_range(start, periods=len(rows), freq="B", name="date")
    df = pd.DataFrame(rows, columns=["open", "high", "low", "close"], index=idx, dtype=float)
    df["volume"] = 1e6
    return df


def test_next_open_target_hit():
    o = simulate_from_levels(bars([(100, 101, 99, 100), (100, 111, 99, 110)]), "next_open", None, 95,
                             cost=0.0)
    assert o.state == "target" and o.entry_price == 100 and o.exit_price == 110
    assert o.r == pytest.approx(2.0) and o.bars_held == 2
    assert o.entry_date == date(2026, 1, 5)


def test_stop_hit():
    o = simulate_from_levels(bars([(100, 101, 99, 100), (99, 100, 94, 95)]), "next_open", None, 95, cost=0.0)
    assert o.state == "stop" and o.exit_price == 95 and o.r == pytest.approx(-1.0)


def test_same_bar_both_is_stop():
    o = simulate_from_levels(bars([(100, 112, 94, 100)]), "next_open", None, 95, cost=0.0)
    assert o.state == "stop"


def test_gap_through_stop_exits_at_open():
    o = simulate_from_levels(bars([(100, 101, 99, 100), (90, 91, 88, 89)]), "next_open", None, 95, cost=0.0)
    assert o.state == "stop" and o.exit_price == 90 and o.r == pytest.approx(-2.0)


def test_expired_after_20_bars():
    rows = [(100, 101, 99, 100)] * 19 + [(100, 102, 99, 101)] + [(101, 120, 100, 119)]
    o = simulate_from_levels(bars(rows), "next_open", None, 95, cost=0.0)
    assert o.state == "expired" and o.bars_held == 20 and o.exit_price == 101
    assert o.r == pytest.approx(0.2)
    assert o.mfe_r == pytest.approx(0.4)


def test_buy_stop_not_triggered_after_3_bars():
    rows = [(100, 101, 99, 100)] * 3
    assert simulate_from_levels(bars(rows), "buy_stop", 105, 95).state == "not_triggered"
    assert simulate_from_levels(bars(rows[:2]), "buy_stop", 105, 95).state == "pending"


def test_buy_stop_entry_is_max_of_open_and_trigger():
    o = simulate_from_levels(bars([(100, 104, 99, 103), (107, 108, 106, 107)]), "buy_stop", 105, 95)
    assert o.state == "open" and o.entry_price == 107 and o.entry_date == date(2026, 1, 6)


def test_pending_when_no_bars():
    assert simulate_from_levels(bars([])[:0], "next_open", None, 95).state == "pending"


def test_open_when_still_running():
    o = simulate_from_levels(bars([(100, 101, 99, 100), (100, 103, 98, 102)]), "next_open", None, 95)
    assert o.state == "open" and o.exit_price is None and o.bars_held == 2


def test_entry_below_stop_is_not_triggered():
    assert simulate_from_levels(bars([(94, 96, 93, 95)]), "next_open", None, 95).state == "not_triggered"


def test_r_includes_costs():
    o = simulate_from_levels(bars([(100, 101, 99, 100), (100, 111, 99, 110)]), "next_open", None, 95,
                             cost=0.001)
    assert o.r == pytest.approx(1.98)


def test_symbol_history_non_overlapping_and_low_sample():
    b = random_walk(700, seed=1, drift=0.002, vol=0.03)
    res = symbol_history(b, "pullback", "stocks")
    assert 0 < res.n < 29  # 29 raw signals, overlaps removed
    dates = [c["signal_date"] for c in res.cases]
    assert dates == sorted(dates) and len(set(dates)) == len(dates)
    assert res.low_sample == (res.n < 10)
    assert res.expectancy == pytest.approx(np.mean([c["r"] for c in res.cases]), abs=1e-4)
    assert all(c["signal_date"] < b.index[-1].date() for c in res.cases)


def test_symbol_history_empty_when_no_signals():
    res = symbol_history(random_walk(100), "vcp", "stocks")
    assert res.n == 0 and res.low_sample and res.win_rate is None and res.expectancy is None


def test_monte_carlo_deterministic_and_bounded():
    b = random_walk(600, seed=2, drift=0.01, vol=0.01)
    e = float(b["close"].iloc[-1])
    p1 = monte_carlo(b, e, e * 0.95, e * 1.10)
    p2 = monte_carlo(b, e, e * 0.95, e * 1.10)
    assert p1 == p2 and 0 <= p1 <= 1 and p1 > 0.5
    down = random_walk(600, seed=2, drift=-0.01, vol=0.01)
    assert monte_carlo(down, 100, 95, 110) < 0.5
    assert monte_carlo(random_walk(50), 100, 95, 110) is None


def test_setup_stats_splits_bull_bear():
    b = random_walk(700, seed=1, drift=0.002, vol=0.03)
    bench_close = [100 * 1.002**i for i in range(400)] + [100 * 1.002**400 * 0.997**i for i in range(300)]
    bench = b.copy()
    bench["close"] = bench_close
    out = setup_stats([("A", b), ("B", b)], "pullback", "stocks", bench)
    assert set(out) == {"all", "bull", "bear"}
    assert out["all"].n == out["bull"].n + out["bear"].n
    assert out["bull"].n > 0 and out["bear"].n > 0
    assert out["all"].n == 2 * symbol_history(b, "pullback", "stocks").n
    assert out["all"].cases == []


def test_fixed_target_price_is_used_when_given():
    # next open gaps up to 103; plan target fixed at 110 (from close 100, stop 95)
    rows = [(103, 104, 102, 103), (103, 110.5, 102, 110)]
    o = simulate_from_levels(bars(rows), "next_open", None, 95, target=110, cost=0.0)
    assert o.state == "target" and o.exit_price == 110
    assert o.r == pytest.approx((110 - 103) / (103 - 95))


def test_gap_beyond_fixed_target_voids_plan():
    o = simulate_from_levels(bars([(111, 112, 110, 111)]), "next_open", None, 95, target=110)
    assert o.state == "not_triggered"


def test_setup_stats_counts_not_triggered_per_bucket():
    b = random_walk(700, seed=1, drift=0.002, vol=0.03)
    bench = b.copy()
    out = setup_stats([("A", b)], "pullback", "stocks", bench)
    sym = symbol_history(b, "pullback", "stocks")
    assert out["all"].not_triggered == sym.not_triggered
    assert out["bull"].not_triggered + out["bear"].not_triggered <= out["all"].not_triggered
    assert out["bull"].not_triggered + out["bear"].not_triggered > 0


def test_setup_stats_without_benchmark_only_all():
    b = random_walk(700, seed=1, drift=0.002, vol=0.03)
    out = setup_stats([("A", b)], "pullback", "stocks", None)
    assert set(out) == {"all"} and out["all"].bucket == "all" and out["all"].n > 0
    out2 = setup_stats([("A", b)], "pullback", "stocks", b)
    assert out2["bull"].bucket == "bull" and out2["bear"].bucket == "bear"


def test_rows_have_exit_dates():
    b = random_walk(700, seed=1, drift=0.002, vol=0.03)
    rows: list = []
    out = setup_stats([("A", b)], "pullback", "stocks", b.copy(), collect=rows)
    assert len(rows) == out["all"].n > 0
    r = rows[0]
    assert set(r) == {"symbol", "signal_date", "exit_date", "r", "bucket"} and r["symbol"] == "A"
    assert all(x["exit_date"] >= x["signal_date"] for x in rows)
