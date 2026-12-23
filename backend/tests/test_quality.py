from datetime import date

import pandas as pd

from app.quality import check_bars
from tests.factories import make_bars


def _bars(n=300, end="2026-12-01"):
    b = make_bars([100 * 1.001**i for i in range(n)])
    b.index = pd.bdate_range(end=end, periods=n, name="date")
    return b


S = date(2026, 12, 1)


def test_clean_bars_have_no_issues():
    assert check_bars(_bars(), "stocks", S) == []


def test_recent_inconsistent_bar_is_error():
    b = _bars()
    b.iloc[-5, b.columns.get_loc("high")] = b["close"].iloc[-5] * 0.98
    issues = check_bars(b, "stocks", S)
    assert [(i["check"], i["severity"]) for i in issues] == [("high_low_consistency", "error")]
    assert issues[0]["first_date"] == b.index[-5].date().isoformat()


def test_tiny_adjustment_rounding_tolerated():
    b = _bars()
    b.iloc[-5, b.columns.get_loc("high")] = b["close"].iloc[-5] * 0.999
    assert check_bars(b, "stocks", S) == []


def test_old_bad_bar_is_only_warning():
    b = _bars(n=600)
    b.iloc[10, b.columns.get_loc("low")] = 0.0
    issues = check_bars(b, "stocks", S)
    assert [(i["check"], i["severity"]) for i in issues] == [("positive_prices", "warning")]


def test_recent_zero_price_is_error():
    b = _bars()
    b.iloc[-3, b.columns.get_loc("close")] = 0.0
    assert ("positive_prices", "error") in [(i["check"], i["severity"]) for i in check_bars(b, "stocks", S)]


def test_big_move_and_stale_warnings():
    b = _bars()
    for col in ("open", "high", "low", "close"):
        b.iloc[-10:, b.columns.get_loc(col)] *= 1.8
    stock = [(i["check"], i["severity"]) for i in check_bars(b, "stocks", S)]
    assert ("big_move", "warning") in stock
    assert "big_move" not in [i["check"] for i in check_bars(b, "crypto", S)]
    old = _bars(end="2026-11-13")  # 12 trading days before the session
    assert ("stale", "warning") in [(i["check"], i["severity"]) for i in check_bars(old, "stocks", S)]


def test_duplicate_dates_and_negative_volume_are_errors():
    b = _bars()
    b.iloc[-2, b.columns.get_loc("volume")] = -5
    b = pd.concat([b, b.iloc[[-1]]])
    checks = {(i["check"], i["severity"]) for i in check_bars(b, "stocks", S)}
    assert {("negative_volume", "error"), ("dates_unique_increasing", "error")} <= checks


def test_old_duplicate_date_is_only_a_warning():
    b = _bars(400)
    b = pd.concat([b.iloc[:10], b.iloc[[9]], b.iloc[10:]])           # duplicate far back (outside the last 300 bars)
    issues = [i for i in check_bars(b, "stocks", S) if i["check"] == "dates_unique_increasing"]
    assert [i["severity"] for i in issues] == ["warning"]


def test_missing_column_and_infinite_price_are_errors_with_the_right_label():
    import numpy as np

    b = _bars().drop(columns=["volume"])
    issues = check_bars(b, "stocks", S)
    assert [(i["check"], i["severity"]) for i in issues] == [("invalid_data", "error")]
    c = _bars()
    c.iloc[-3, c.columns.get_loc("close")] = np.inf
    issues = check_bars(c, "stocks", S)
    assert ("non_finite_price", "error") in {(i["check"], i["severity"]) for i in issues}
    assert not any(i["check"] == "high_low_consistency" for i in issues)


def test_the_quick_check_never_passes_what_the_schema_refuses():
    import numpy as np

    from app import quality
    rng = np.random.default_rng(3)
    idx = pd.bdate_range("2024-01-01", periods=60)
    caught = 0
    for i in range(300):
        c = 100 * np.cumprod(1 + rng.normal(0, 0.01, 60))
        b = pd.DataFrame({"open": c, "high": c * 1.01, "low": c * 0.99, "close": c, "volume": 1e6}, index=idx)
        if i % 3:
            col = rng.choice(["open", "high", "low", "close", "volume"])
            b.iloc[rng.integers(60), b.columns.get_loc(col)] *= rng.choice([-1, 0, 0.5, 0.996, 1.004, 2, np.inf])
        if i % 10 == 9:
            b.index = b.index[rng.permutation(60)]
        try:
            quality.SCHEMA.validate(b, lazy=True)
            ok = True
        except quality.pa.errors.SchemaErrors:
            ok = False
        assert quality._healthy(b) == ok, i
        caught += not ok
    assert caught > 50
