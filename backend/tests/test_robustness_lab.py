import numpy as np
import pandas as pd
import pytest

from scripts.robustness_lab import banded, bootstrap_share, verdict


def test_banded_trades_only_when_a_weight_moves_enough():
    t = pd.DataFrame({"A": [np.nan, 0.2, 0.25, 0.31, 0.31], "B": [np.nan, 0.0, 0.0, 0.0, 0.2]},
                     index=pd.date_range("2025-01-01", periods=5))
    out = banded(t, 0.10)
    assert np.isnan(out.iloc[0]).all() and out.iloc[1].tolist() == [0.2, 0.0]
    assert np.isnan(out.iloc[2]).all()                       # +0.05: inside the band
    assert out.iloc[3].tolist() == [0.31, 0.0]               # +0.11 since the last trade
    assert out.iloc[4].tolist() == [0.31, 0.2]


def test_bootstrap_share_and_verdict():
    idx = pd.date_range("2020-01-01", periods=400)
    rng = np.random.default_rng(2)
    good = pd.Series(np.cumprod(1 + 0.002 + rng.normal(0, 0.01, 400)), index=idx)
    bad = pd.Series(np.cumprod(1 - 0.001 + rng.normal(0, 0.02, 400)), index=idx)
    assert bootstrap_share(good, bad, n=200) > 0.95
    assert bootstrap_share(bad, good, n=200) < 0.05
    assert verdict(0.8, 0.95) and not verdict(0.7, 0.99) and not verdict(0.9, 0.85)


def test_grid_runs_in_vectorbt():
    pytest.importorskip("vectorbt")
    from scripts.robustness_lab import BASELINE, hold_equity, run_grid

    idx = pd.date_range("2020-01-01", periods=500, name="date")
    rng = np.random.default_rng(4)
    closes = {c: pd.Series(100 * np.exp(np.cumsum(0.001 + rng.normal(0, 0.03, 500))), index=idx) for c in ("BTC", "ETH")}
    eq = run_grid(closes, [BASELINE, ((10, 40, 90), 0.35, 0.05)])
    assert set(eq) == {BASELINE, ((10, 40, 90), 0.35, 0.05)} and (eq[BASELINE].iloc[-1] > 0)
    assert hold_equity(closes).iloc[-1] > 0
