import numpy as np
import pandas as pd
import pytest

from app.engine.setups import SETUPS
from app.engine.setups.base import clean, trend_template
from tests.engine.setups.helpers import lookahead_bars, random_walk
from tests.factories import make_bars


@pytest.mark.parametrize("name", sorted(SETUPS))
@pytest.mark.parametrize("market", ["stocks", "crypto"])
def test_no_lookahead(name, market):
    bars = lookahead_bars(name, market)
    full = SETUPS[name].signals(bars, market)
    assert full.any(), "fixture must make the setup fire, otherwise the test is vacuous"
    rng = np.random.default_rng(3)
    for k in sorted(set(rng.integers(380, len(bars), 5)) | {int(full.values.nonzero()[0][0]) + 1}):
        part = SETUPS[name].signals(bars.iloc[:k], market)
        pd.testing.assert_series_equal(full.iloc[:k], part, check_names=False)


@pytest.mark.parametrize("name", sorted(SETUPS))
def test_short_history_returns_all_false(name):
    bars = random_walk(50)
    s = SETUPS[name].signals(bars, "stocks")
    assert len(s) == 50 and not s.any()


@pytest.mark.parametrize("name", sorted(SETUPS))
def test_nan_rows_and_zero_volume_do_not_raise(name):
    bars = random_walk(400)
    bars.iloc[100:103] = np.nan
    bars.iloc[200:260, bars.columns.get_loc("volume")] = 0.0
    s = SETUPS[name].signals(bars, "stocks")
    assert s.dtype == bool and len(s) == len(bars)
    assert not s.iloc[100:103].any()


def test_clean_drops_bad_rows():
    b = make_bars([1, 2, 3, 4])
    b.iloc[1, b.columns.get_loc("close")] = np.nan
    b.iloc[2, b.columns.get_loc("close")] = 0
    assert len(clean(b)) == 2


def test_trend_template_true_in_steady_uptrend():
    b = make_bars([100 * 1.003**i for i in range(300)])
    assert trend_template(b, "stocks").iloc[-1]
    assert not trend_template(b, "stocks").iloc[100]  # SMA200 not formed yet


@pytest.mark.parametrize("name", sorted(SETUPS))
def test_candidate_fields(name):
    bars = random_walk(500, seed=11)
    c = SETUPS[name].candidate(bars, len(bars) - 1, "TEST", "stocks")
    assert c.symbol == "TEST" and c.setup == name and c.market == "stocks"
    assert c.entry_ref > 0 and c.structure_low > 0 and c.atr > 0
    assert 0 <= c.quality <= 1
    assert c.dollar_volume > 0
    assert c.signal_date == bars.index[-1].date()
    assert all(isinstance(v, bool) for v in c.checks.values()) and c.checks


@pytest.mark.parametrize("name", sorted(SETUPS))
def test_batched_candidates_match_single(name):
    bars = lookahead_bars(name, "stocks")
    idx = [int(i) for i in SETUPS[name].signals(bars, "stocks").to_numpy().nonzero()[0][:5]]
    batch = SETUPS[name].candidates(bars, idx, "S", "stocks")
    assert batch == [SETUPS[name].candidate(bars, i, "S", "stocks") for i in idx]
