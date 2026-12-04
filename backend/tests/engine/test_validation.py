from datetime import date, timedelta

import pytest

from app.engine.validation import build_validation, calibration, periods, predict_walk_forward


def row(sym, sig, ex, r, bucket="bull"):
    return {"symbol": sym, "signal_date": sig, "exit_date": ex, "r": r, "bucket": bucket}


D0 = date(2020, 1, 1)


def d(n):
    return D0 + timedelta(days=n)


def test_symbol_prior_used_when_enough():
    rows = [row("A", d(i * 10), d(i * 10 + 5), 1.0 if i < 9 else -1.0) for i in range(12)]
    target = row("A", d(200), d(210), 1.0)
    preds = predict_walk_forward(rows + [target])
    assert preds[-1] == 0.75  # 9 wins of 12 prior exits


def test_no_lookahead():
    # 10 wins on A that exit AFTER the target's signal date must not be used
    future = [row("A", d(i), d(300 + i), 1.0) for i in range(10)]
    target = row("A", d(100), d(110), -1.0)
    preds = predict_walk_forward(future + [target])
    assert preds[-1] is None  # no symbol prior, no universe prior (all exits are later)


def test_falls_back_to_bucket_then_all_then_none():
    others = [row(f"S{i}", d(i), d(i + 3), 1.0 if i % 2 else -1.0, bucket="bear") for i in range(40)]
    t_bear = row("Z", d(100), d(105), 1.0, bucket="bear")
    t_bull = row("Y", d(100), d(105), 1.0, bucket="bull")
    t_none = row("X", d(10), d(12), 1.0, bucket="bull")
    preds = predict_walk_forward(others + [t_bear, t_bull, t_none])
    assert preds[-3] == 0.5          # same bucket has 40 prior exits
    assert preds[-2] == 21 / 41      # bull bucket too small -> all states: 40 others + X (exited day 12, a win)
    assert preds[-1] is None         # only 7 prior exits in total


def test_symbol_prior_limited_to_max_years():
    old = [row("A", d(i), d(i + 2), 1.0) for i in range(12)]  # 2020
    target = row("A", date(2031, 6, 1), date(2031, 6, 10), 1.0)
    assert predict_walk_forward(old + [target])[-1] is None  # >10 years old; universe has < 30


def test_calibration_buckets_and_ci():
    pairs = [(0.78, True)] * 6 + [(0.78, False)] * 4 + [(0.35, False)] * 3 + [(0.35, True)]
    out = {b["bucket"]: b for b in calibration(pairs)}
    assert out["≥70"]["n"] == 10 and out["≥70"]["actual"] == 0.6 and abs(out["≥70"]["predicted"] - 0.78) < 1e-9
    assert out["30–40"]["n"] == 4 and 0 <= out["30–40"]["ci"][0] <= out["30–40"]["ci"][1] <= 1
    assert "<30" not in out  # empty buckets omitted


def test_periods_split_at_cutoff():
    rows = [row("A", date(2020, 5, 1), date(2020, 5, 9), 1.0), row("A", date(2025, 5, 1), date(2025, 5, 9), -1.0)]
    p = periods(rows, date(2026, 12, 1), 3)
    assert p["cutoff"] == "2023-12-01" and p["older"]["n"] == 1 and p["recent"]["n"] == 1
    assert p["older"]["win_rate"] == 1.0 and p["recent"]["expectancy"] == -1.0


def test_build_validation_shape():
    rows = [row(f"S{i}", d(i), d(i + 3), 1.0 if i % 3 else -1.0) for i in range(80)]
    v = build_validation(rows, date(2026, 12, 1), 3)
    assert v["n_trades"] == 80 and v["n_predicted"] > 0 and v["calibration"] and "older" in v["periods"]


def test_walk_forward_blend_with_k():
    sym_rows = [row("A", d(i * 10), d(i * 10 + 5), 1.0) for i in range(5)]  # 5 symbol wins
    others = [row(f"S{i}", d(i), d(i + 3), 1.0 if i % 2 else -1.0) for i in range(40)]  # universe 50%
    target = row("A", d(200), d(210), 1.0)
    preds = predict_walk_forward(sym_rows + others + [target], k=5)
    uni = (20 + 5) / 45  # all-states prior including A's 5 wins
    assert preds[-1] == pytest.approx(0.5 * 1.0 + 0.5 * uni)


def test_brier():
    from app.engine.validation import brier

    assert brier([(1.0, True), (0.0, False)]) == 0.0
    assert brier([(1.0, False)]) == 1.0
    assert brier([]) is None


def test_walk_forward_expectancy_uses_only_exited_trades():
    from datetime import date, timedelta

    from app.config import set_overrides
    from app.engine.validation import predict_walk_forward

    set_overrides({"odds.min_setup_cases": 2, "odds.min_cases": 50})
    d = date(2020, 1, 1)
    rows = [{"symbol": f"S{i}", "signal_date": d + timedelta(days=10 * i), "exit_date": d + timedelta(days=10 * i + 5),
             "r": r, "bucket": None} for i, r in enumerate([2.0, -1.0, 0.5, 3.0])]
    rows.append({"symbol": "Z", "signal_date": d + timedelta(days=36), "exit_date": d + timedelta(days=40), "r": 1.0,
                 "bucket": None})
    exp = predict_walk_forward(rows, 0, field="r")
    assert exp[:2] == [None, None]                      # fewer than 2 exited trades
    assert exp[2] == pytest.approx(0.5)                 # (2 − 1) / 2
    assert exp[3] == pytest.approx(0.5)                 # day 30: trades 0–2 exited, (2 − 1 + 0.5) / 3
    assert exp[4] == pytest.approx(1.125)               # day 36: trade 3 exited on day 35 too
    assert predict_walk_forward(rows, 0)[2] == pytest.approx(0.5)   # win rate unchanged by default
