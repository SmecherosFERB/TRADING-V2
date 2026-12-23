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
    res = symbol_history(random_walk(100), "pullback", "stocks")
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
    assert set(r) == {"symbol", "signal_date", "exit_date", "r", "bucket", "quality", "dollar_volume", "risk_frac", "gap_r"}
    assert r["symbol"] == "A" and 0 <= r["quality"] <= 1 and r["dollar_volume"] > 0
    assert all(x["exit_date"] >= x["signal_date"] for x in rows)


def test_marks_value_the_open_trade_daily_and_a_delisted_one_is_closed_at_the_last_price():
    ix = pd.bdate_range("2024-01-01", periods=5)
    b = pd.DataFrame({"open": [100, 101, 103, 98, 96], "high": [102, 104, 104, 99, 97], "low": [99, 100, 98, 95, 94],
                      "close": [101, 103, 99, 96, 95.0]}, ix)
    marks: list = []
    kw = dict(mode="partial_trail", target=200.0, trail_max_bars=40, cost=0.0)
    out = simulate_from_levels(b, "next_open", None, 90.0, marks=marks, **kw)
    assert out.state == "open" and [r for _, r in marks] == pytest.approx([0.1, 0.3, -0.1, -0.4, -0.5])
    dead = simulate_from_levels(b, "next_open", None, 90.0, ended=True, **kw)
    assert dead.state == "expired" and dead.r == -0.5 and dead.exit_date == ix[-1].date()


def _ema(n, value):
    import numpy as np
    return np.full(n, float(value))


def test_partial_trail_half_at_2r_rest_on_ema20():
    rows = [(100, 101, 99, 100), (100, 105, 99, 104), (104, 111, 103, 109), (109, 110, 103, 104)]
    ema = _ema(len(rows), 0.0)
    ema[3] = 106.0  # the 4th close (104) is below EMA20 -> rest exits at 104
    o = simulate_from_levels(bars(rows), "next_open", None, 95, cost=0.0, mode="partial_trail", ema20=ema)
    assert o.state == "trail" and o.exit_price == 104
    assert o.r == pytest.approx(0.5 * 2.0 + 0.5 * 0.8)


def test_partial_same_bar_stop_first():
    o = simulate_from_levels(bars([(100, 112, 94, 100)]), "next_open", None, 95, cost=0.0, mode="partial_trail",
                             ema20=_ema(1, 0))
    assert o.state == "stop" and o.r == pytest.approx(-1.0)


def test_partial_breakeven_after_half():
    rows = [(100, 101, 99, 100), (100, 111, 99, 110), (110, 110, 99, 100)]  # half at 110, rest stopped at entry 100
    o = simulate_from_levels(bars(rows), "next_open", None, 95, cost=0.0, mode="partial_trail", ema20=_ema(3, 0))
    assert o.r == pytest.approx(0.5 * 2.0 + 0.0) and o.exit_price == 100


def test_trail_ema20_exit_and_no_target():
    rows = [(100, 101, 99, 100), (100, 120, 99, 119), (119, 125, 118, 124), (124, 124, 112, 113)]
    ema = _ema(4, 0.0)
    ema[3] = 115.0
    o = simulate_from_levels(bars(rows), "next_open", None, 95, cost=0.0, mode="trail_ema20", ema20=ema)
    assert o.state == "trail" and o.exit_price == 113 and o.r == pytest.approx(13 / 5)


def test_chandelier_trails_up_never_below_initial():
    rows = [(100, 101, 99, 100), (100, 120, 99, 119), (119, 121, 105, 106)]
    atr = _ema(3, 2.0)  # level after bar 2: max(95, 120 - 3*2) = 114 -> bar 3 low 105 hits it
    o = simulate_from_levels(bars(rows), "next_open", None, 95, cost=0.0, mode="chandelier", atr=atr)
    assert o.state == "trail" and o.exit_price == 114 and o.r == pytest.approx(14 / 5)


def test_short_fixed_stop_target_with_borrow_cost():
    rows = [(100, 101, 99, 100), (100, 101, 89, 90)]
    o = simulate_from_levels(bars(rows), "next_open", None, 105, cost=0.0, direction="short", short_daily=0.001)
    assert o.state == "target" and o.exit_price == 90
    assert o.r == pytest.approx(2.0 - 0.001 * 2 * 100 / 5)


def test_short_gap_through_stop_exits_at_open():
    o = simulate_from_levels(bars([(100, 101, 99, 100), (110, 112, 109, 111)]), "next_open", None, 105, cost=0.0,
                             direction="short")
    assert o.state == "stop" and o.exit_price == 110 and o.r == pytest.approx(-2.0)


def test_short_sell_stop_trigger():
    rows = [(100, 101, 99, 100), (99, 99, 96, 97)]
    o = simulate_from_levels(bars(rows), "buy_stop", 98, 102, cost=0.0, direction="short", target_r=2.0)
    assert o.entry_price == 98 and o.state == "open"



def test_monte_carlo_short():
    from app.engine.odds import monte_carlo

    down = random_walk(400, seed=3, drift=-0.003, vol=0.02)
    last = float(down["close"].iloc[-1])
    p = monte_carlo(down, last, last * 1.05, last * 0.90)
    assert p is not None and 0 <= p <= 1
