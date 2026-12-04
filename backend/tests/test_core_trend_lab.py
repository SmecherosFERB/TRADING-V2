from scripts.core_trend_lab import adopt


def p(ts, td, tc, hs, hd):
    return {"trend": {"sharpe": ts, "max_drawdown": td, "cagr": tc}, "hold": {"sharpe": hs, "max_drawdown": hd, "cagr": 0.1}}


def test_adopt_needs_all_three_in_both_periods():
    good = {"periods": {"older": p(1.2, -0.3, 0.2, 0.9, -0.7), "recent": p(0.8, -0.25, 0.05, 0.5, -0.6)}}
    assert adopt(good)
    assert not adopt({"periods": {**good["periods"], "recent": p(0.4, -0.25, 0.05, 0.5, -0.6)}})    # Sharpe lower
    assert not adopt({"periods": {**good["periods"], "recent": p(0.8, -0.65, 0.05, 0.5, -0.6)}})    # deeper drawdown
    assert not adopt({"periods": {**good["periods"], "recent": p(0.8, -0.25, -0.01, 0.5, -0.6)}})   # losing
