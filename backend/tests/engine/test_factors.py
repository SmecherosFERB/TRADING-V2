"""Factor test: does a per-trade number predict the trade's R? (design 2026-12-12, U7)"""
from datetime import date

import numpy as np

from app.engine.factors import factor_test


def rows(n_months=36, per_month=40, signal=1.0, seed=0):
    rng = np.random.default_rng(seed)
    out = []
    for m in range(n_months):
        d = date(2020 + m // 12, m % 12 + 1, 15)
        x = rng.normal(0, 1, per_month)
        r = signal * 0.3 * x + rng.normal(0, 1, per_month)
        out += [{"signal_date": d, "x": float(a), "r": float(b)} for a, b in zip(x, r, strict=True)]
    return out


def test_a_real_predictor_passes_in_both_periods():
    res = factor_test(rows(signal=1.0), "x", cut=date(2021, 7, 1))
    assert res["predicts"] is True
    for p in ("older", "recent"):
        assert res[p]["ic"] > 0.15 and res[p]["t"] >= 2 and res[p]["top_r"] > res[p]["bottom_r"]


def test_noise_does_not_pass_and_thin_months_are_skipped():
    res = factor_test(rows(signal=0.0, seed=3), "x", cut=date(2021, 7, 1))
    assert res["predicts"] is False
    thin = factor_test(rows(per_month=5), "x", cut=date(2021, 7, 1))
    assert thin["older"]["months"] == 0 and thin["predicts"] is False   # under 10 trades a month: no IC
