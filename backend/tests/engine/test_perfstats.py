"""Performance statistics and the Deflated Sharpe Ratio (Bailey & López de Prado 2014; design 2026-12-12, U2)."""
import numpy as np
import pandas as pd
import pytest

from app.engine import perfstats as ps


def equity(rets, start="2020-01-01"):
    idx = pd.bdate_range(start, periods=len(rets) + 1)
    return pd.Series(np.cumprod(np.r_[1.0, 1 + np.asarray(rets)]), index=idx)


def test_basic_stats_of_a_known_series():
    eq = equity([0.01, -0.02, 0.03, 0.0, -0.01] * 50)
    st = ps.stats(eq)
    r = eq.pct_change().dropna()
    assert st["sharpe"] == pytest.approx(r.mean() / r.std() * np.sqrt(252))
    assert st["vol"] == pytest.approx(r.std() * np.sqrt(252))
    assert st["max_drawdown"] == pytest.approx(float((eq / eq.cummax() - 1).min()))
    down = r[r < 0]
    assert st["sortino"] == pytest.approx(r.mean() / np.sqrt((np.minimum(r, 0) ** 2).mean()) * np.sqrt(252))
    assert len(down) and st["worst_year"] <= st["best_year"]


def test_monthly_table_has_one_row_per_year_and_compounds_the_days():
    eq = equity([0.001] * 300, start="2021-01-01")
    tab = ps.monthly_table(eq)
    assert list(tab.index) == [2021, 2022]
    assert tab.loc[2021, "Feb"] == pytest.approx((1.001 ** 20) - 1, rel=1e-6)   # Feb 2021 has 20 business days
    assert "Year" in tab.columns


def test_deflated_sharpe_falls_as_more_variants_were_tried():
    rng = np.random.default_rng(1)
    r = pd.Series(rng.normal(0.0006, 0.01, 2000))                     # Sharpe ≈ 0.95 a year
    psr = ps.probabilistic_sharpe(r, 0.0)
    d1, d60 = ps.deflated_sharpe(r, trials=1), ps.deflated_sharpe(r, trials=60)
    assert 0.9 < psr <= 1.0 and d1 == pytest.approx(psr, abs=1e-9)      # one trial: nothing to deflate
    assert d60 < d1
    noise = pd.Series(rng.normal(0.0, 0.01, 2000))
    assert ps.deflated_sharpe(noise, trials=60) < 0.5                   # no edge: low probability


def test_profit_factor_is_gross_profit_over_gross_loss():
    assert ps.profit_factor([2.0, -1.0, 1.0, -1.0]) == pytest.approx(1.5)
    assert ps.profit_factor([1.0, 2.0]) is None and ps.profit_factor([]) is None   # no losses: undefined


def test_monte_carlo_shuffles_the_order_and_shows_worse_drawdowns_than_the_one_history():
    rng = np.random.default_rng(2)
    pnl = list(rng.normal(0.0005, 0.005, 600))            # each trade's result as a share of the account
    pnl_sorted = sorted(pnl, reverse=True)                # the unluckiest order: every loser in one row at the end
    mc = ps.monte_carlo_drawdowns(pnl_sorted, runs=500, seed=1)
    history = ps.max_drawdown_of(pnl_sorted)
    assert mc["runs"] == 500 and history < mc["worst_5pct"] <= mc["median"] < 0   # shuffles are milder than that
    calm = ps.monte_carlo_drawdowns(pnl, runs=500, seed=1)
    assert calm["worst_5pct"] < calm["median"]            # and they show a range, not one number
    again = ps.monte_carlo_drawdowns(pnl_sorted, runs=500, seed=1)
    assert again == mc                                    # reproducible


def test_rolling_windows_count_how_often_the_account_beats_the_benchmark():
    import numpy as np
    import pandas as pd

    idx = pd.bdate_range("2015-01-01", "2024-12-31")
    rng = np.random.default_rng(1)
    bench = pd.Series(np.cumprod(1 + rng.normal(0.0003, 0.01, len(idx))), index=idx)
    better = pd.Series(np.cumprod(1 + rng.normal(0.0008, 0.008, len(idx))), index=idx)
    r = ps.rolling_vs(better, bench, years=3)
    assert r["windows"] > 60 and r["sharpe_share"] > 0.8 and 0 <= r["return_share"] <= 1
    same = ps.rolling_vs(bench, bench, years=3)
    assert same["sharpe_share"] == 0.0                         # never strictly higher than itself


def test_block_bootstrap_range_of_the_sharpe_difference():
    import numpy as np
    import pandas as pd

    idx = pd.bdate_range("2015-01-01", "2024-12-31")
    rng = np.random.default_rng(2)
    bench = pd.Series(rng.normal(0.0003, 0.01, len(idx)), index=idx)
    strong = bench * 0.5 + 0.0008
    b = ps.bootstrap_sharpe_diff(strong, bench, runs=300, block=21, seed=3)
    assert b["p5"] > 0 and b["p5"] <= b["median"] <= b["p95"] and b["share_above_zero"] > 0.95
    twin = pd.Series(rng.permutation(bench.to_numpy()), index=idx)          # same returns reshuffled: no edge
    noise = ps.bootstrap_sharpe_diff(twin, bench, runs=300, block=21, seed=3)
    assert noise["p5"] < 0 < noise["p95"]
