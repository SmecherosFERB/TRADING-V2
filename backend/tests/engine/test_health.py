"""Strategy health check and kill switch (design 2026-12-12, U4)."""
import numpy as np

from app.engine.health import check


def rs(mean, n, sd=1.0, seed=0):
    r = np.random.default_rng(seed).normal(0, 1, n)
    r = (r - r.mean()) / r.std(ddof=1) * sd + mean            # exactly this mean and spread
    return list(r)


def test_too_early_under_30_closed_trades():
    h = check(rs(-1.0, 29), backtest_r=0.05)
    assert h["status"] == "too_early" and h["n"] == 29


def test_paused_only_when_below_zero_and_clearly_below_the_backtest():
    bad = check(rs(-0.40, 40), backtest_r=0.05)                 # SE = 1/√40 ≈ 0.158 → 0.05 − 0.32 = −0.27 > −0.40
    assert bad["status"] == "paused"
    assert bad["reason"].startswith("Paused by the health check: live −0.40R per trade over 40 trades vs +0.05R in the backtest")
    unlucky = check(rs(-0.20, 40), backtest_r=0.05)             # below zero, but within 2 SE of the backtest
    assert unlucky["status"] == "ok"
    fine = check(rs(0.10, 40), backtest_r=0.05)
    assert fine["status"] == "ok" and fine["live_r"] == 0.1
    assert check(rs(-0.40, 40), backtest_r=None)["status"] == "ok"   # no backtest number: never paused
