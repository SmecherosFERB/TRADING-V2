import pytest

from app.performance import daily_returns, performance


def rows(rs, sized=0.5, start_day=2):
    return [{"r": r, "exit_date": f"2026-{(i // 20) + 1:02d}-{(i % 20) + start_day:02d}", "state": "target" if r > 0 else "stop",
             "sizing": {"effective_risk_pct": sized} if sized is not None else None} for i, r in enumerate(rs)]


def test_daily_returns_use_stored_risk_and_fallback():
    s = daily_returns(rows([2.0], sized=0.5) + rows([1.0], sized=None, start_day=3), fallback_risk_pct=1.0)
    assert s.loc["2026-01-02"] == pytest.approx(0.01) and s.loc["2026-01-03"] == pytest.approx(0.01)


def test_daily_returns_fill_business_days_with_zero():
    s = daily_returns(rows([1.0]) + [{"r": -1.0, "exit_date": "2026-01-09", "sizing": {"effective_risk_pct": 1}}], 1.0)
    assert len(s) == 6 and s.loc["2026-01-05"] == 0  # Fri 2 … Fri 9, business days


def test_performance_not_enough_below_5():
    assert performance(rows([1.0, -1.0, 2.0, 1.0]), 1.0) == {"enough": False, "n": 4}


def test_performance_metrics():
    out = performance(rows([2.0, -1.0, 2.0, -1.0, -1.0, 2.0]), 1.0)
    assert out["enough"] and out["n"] == 6
    assert out["max_drawdown"] <= 0 and out["profit_factor"] == pytest.approx(6 / 3)
    assert out["best_r"] == 2.0 and out["worst_r"] == -1.0 and out["loss_streak"] == 2 and out["win_streak"] == 1
    assert out["monthly"] and out["monthly"][0]["month"] == "2026-01"
    assert out["total_return"] == pytest.approx((1.01 ** 3) * (0.995 ** 3) - 1, rel=1e-6)



def test_report_loads_nothing_from_the_internet():
    import re

    from app.performance import report_html

    html = report_html(rows([2.0, -1.0, 2.0, -1.0, -1.0, 2.0]), 1.0)
    assert "qtpylib.io" not in html
    assert not re.search(r"<(?:link|script|img)[^>]+(?:href|src)=[\"']?https?://", html, re.I)


def test_stored_zero_risk_is_kept():
    s = daily_returns(rows([2.0], sized=0.0), fallback_risk_pct=1.0)
    assert s.loc["2026-01-02"] == 0.0


def test_crypto_uses_calendar_days_and_365():
    r = rows([1.0]) + [{"r": -1.0, "exit_date": "2026-01-09", "sizing": {"effective_risk_pct": 1}}]
    assert len(daily_returns(r, 1.0, calendar=True)) == 8                         # Fri 2 … Fri 9 incl. the weekend
    six = rows([2.0, -1.0, 2.0, -1.0, -1.0, 2.0])
    stocks, crypto = performance(six, 1.0), performance(six, 1.0, market="crypto")
    assert crypto["sharpe"] != stocks["sharpe"]


def test_report_generation_is_serialised(monkeypatch):
    import threading
    import time

    from app import performance as perf

    active, peak = [0], [0]

    class FakeQS:
        class reports:
            @staticmethod
            def html(ret, output=None, **kw):
                active[0] += 1
                peak[0] = max(peak[0], active[0])
                time.sleep(0.05)
                open(output, "w").write("<html></html>")
                active[0] -= 1

    monkeypatch.setattr(perf, "_qs", lambda: FakeQS)
    ts = [threading.Thread(target=perf.report_html, args=(rows([1.0] * 5), 1.0)) for _ in range(3)]
    for t in ts:
        t.start()
    for t in ts:
        t.join()
    assert peak[0] == 1
