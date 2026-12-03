import pytest

from app.engine.positions import position_metrics, positions_summary


def p(**kw):
    base = {"entry": 11.0, "initial_stop": 8.85, "stop": 8.85, "qty": 34, "status": "open", "opened_at": "2026-12-02",
            "exit_price": None, "closed_at": None}
    base.update(kw)
    return base


def test_metrics_use_position_entry_and_initial_stop():
    m = position_metrics(p(), last_close=13.15, today="2026-12-09")
    assert m["r_now"] == pytest.approx(1.0) and m["pnl_now"] == pytest.approx((13.15 - 11.0) * 34)
    assert m["days_held"] == 5  # trading days Dec 2 → Dec 9


def test_trailed_stop_keeps_initial_r():
    m = position_metrics(p(stop=12.0), last_close=13.15, today="2026-12-09")
    assert m["r_now"] == pytest.approx(1.0)


def test_closed_position_realised():
    m = position_metrics(p(status="closed", exit_price=8.80, closed_at="2026-12-05"), last_close=99, today="2026-12-09")
    assert m["r_now"] == pytest.approx((8.80 - 11.0) / 2.15, abs=1e-3) and m["pnl_now"] == pytest.approx(-2.2 * 34)


def test_summary():
    closed = [p(status="closed", exit_price=13.15, closed_at="2026-12-05"), p(status="closed", exit_price=8.85, closed_at="2026-12-05")]
    s = positions_summary(closed)
    assert s["n"] == 2 and s["win_rate"] == 0.5 and s["avg_r"] == pytest.approx(0.0) and s["total_pnl"] == pytest.approx(0.0)
