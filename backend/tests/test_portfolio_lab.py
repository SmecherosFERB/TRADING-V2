from datetime import date, timedelta

import pytest

from scripts.portfolio_lab import adopt, period_metrics, simulate

D = date(2020, 1, 1)


def t(sym, start, length, r):
    return {"symbol": sym, "signal_date": D + timedelta(days=start), "exit_date": D + timedelta(days=start + length), "r": r}


def test_limits_one_per_symbol_and_max_open():
    trades = [t("A", 0, 10, 1.0), t("A", 1, 5, 2.0), t("B", 2, 5, 1.0), t("C", 3, 5, 1.0)]
    taken = simulate(trades, max_open=2)
    assert [x["symbol"] for x in taken] == ["A", "B"]          # second A is a duplicate, C finds no free slot


def test_correlation_filter_skips_the_same_bet():
    trades = [t("A", 0, 10, 1.0), t("B", 1, 5, -1.0), t("C", 2, 5, 1.0)]
    corr = lambda sym, others, day: 0.9 if sym == "B" else 0.1  # noqa: E731
    assert [x["symbol"] for x in simulate(trades, max_open=8, corr_fn=corr)] == ["A", "C"]


def test_drawdown_brake_halves_risk_only_while_10r_or_more_below_the_peak():
    losers = [t(f"L{i}", i * 2, 1, -1.0) for i in range(10)]            # −10R, each closed before the next opens
    after = [t("X", 30, 1, 4.0), t("Y", 40, 1, 20.0), t("Z", 70, 1, 1.0)]
    taken = simulate(losers + after, max_open=8, brake=True)
    sizes = {x["symbol"]: x["size"] for x in taken}
    assert sizes["L9"] == 1.0 and sizes["X"] == 0.5          # 9R down, then exactly 10R down
    assert sizes["Y"] == 1.0                                  # X won 4R × ½: back to 8R down → full size again
    assert sizes["Z"] == 1.0


def test_period_metrics_and_adoption_rule():
    taken = [{**t("A", 0, 2, 2.0), "size": 1.0}, {**t("B", 5, 2, -1.0), "size": 1.0}, {**t("C", 9, 2, 3.0), "size": 1.0}]
    m = period_metrics(taken)
    assert m["total_r"] == 4.0 and m["max_dd"] == -1.0 and m["mar"] == pytest.approx(4.0)
    base = {"older": {"total_r": 100, "mar": 2.0}, "recent": {"total_r": 50, "mar": 1.5}}
    assert adopt(base, {"older": {"total_r": 95, "mar": 2.5}, "recent": {"total_r": 46, "mar": 1.6}})
    assert not adopt(base, {"older": {"total_r": 85, "mar": 3.0}, "recent": {"total_r": 60, "mar": 2.0}})   # < 90% R
    assert not adopt(base, {"older": {"total_r": 99, "mar": 2.1}, "recent": {"total_r": 50, "mar": 1.4}})   # MAR worse
