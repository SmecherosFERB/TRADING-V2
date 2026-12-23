"""Automatic look-ahead test (design 2026-12-23, G5), in the spirit of Freqtrade's lookahead-analysis: everything the
app decides on a day must be the same whether the price history stops on that day or runs on into the future."""
import dataclasses

import numpy as np
import pandas as pd
import pytest

from app.engine import portfolios as pf
from app.engine.plan import compute_stop
from app.engine.setups import SETUPS
from tests.engine.setups.helpers import lookahead_bars, random_walk


@pytest.mark.parametrize("name", sorted(SETUPS))
@pytest.mark.parametrize("market", ["stocks", "crypto"])
def test_every_signal_and_its_plan_are_the_same_without_the_future(name, market):
    bars = lookahead_bars(name, market)
    setup = SETUPS[name]
    full = setup.signals(bars, market)
    days = [int(i) for i in np.flatnonzero(full.values)]
    assert days, "the fixture must make the setup fire"
    full_c = setup.candidates(bars, days, "X", market)
    for i, c in zip(days, full_c, strict=True):
        cut = bars.iloc[: i + 1]
        assert bool(setup.signals(cut, market).iloc[-1]) is True, f"{name}: signal on {bars.index[i].date()} needs the future"
        part = setup.candidates(cut, [i], "X", market)[0]
        assert dataclasses.asdict(part) == dataclasses.asdict(c), f"{name}: the plan of {bars.index[i].date()} changes with later prices"
        assert compute_stop(part.entry_ref, part.structure_low, part.atr, part.direction) == \
            compute_stop(c.entry_ref, c.structure_low, c.atr, c.direction)


def _universe(n=420, k=8, freq="B"):
    return {f"S{j}": random_walk(n, seed=10 + j, drift=0.0005 * (j - 3), vol=0.02, freq=freq)["close"] for j in range(k)}


def _cut(closes, day):
    return {s: c.loc[:day] for s, c in closes.items()}


def test_portfolio_picks_trend_and_brake_are_the_same_without_the_future():
    closes = _universe()
    bench = random_walk(420, seed=99, drift=0.0006, vol=0.01)["close"]
    days = pf.rebalance_days(bench.index, "monthly")[-6:-1]
    full_m = pf.momentum_schedule(closes, bench, days, 252, 21, 3, True, 0.0, vol_target=0.16, vol_lookback=126)
    full_t = pf.trend_schedule(closes, days, 200)
    for d in days:
        cut, b = _cut(closes, d), bench.loc[:d]
        assert pf.momentum_schedule(cut, b, [d], 252, 21, 3, True, 0.0, vol_target=0.16, vol_lookback=126)[d] == full_m[d]
        assert pf.trend_schedule(cut, [d], 200)[d] == full_t[d]


def test_fast_crypto_trend_is_the_same_without_the_future():
    closes = {s: c for s, c in list(_universe(freq="D").items())[:2]}
    idx = next(iter(closes.values())).index
    days = pf.rebalance_days(idx, "weekly")[-8:-1]
    full = pf.crypto_trend_schedule(closes, days, 28)
    for d in days:
        assert pf.crypto_trend_schedule(_cut(closes, d), [d], 28)[d] == full[d]


def test_a_deliberately_peeking_rule_is_caught():
    """The harness itself: a rule that looks one day ahead must fail the same comparison."""
    c = random_walk(300, seed=4)["close"]

    def peeking(series: pd.Series) -> pd.Series:
        return series.shift(-1) > series          # tomorrow's close: look-ahead

    full = peeking(c)
    mismatches = sum(bool(peeking(c.iloc[:k]).iloc[-1]) != bool(full.iloc[k - 1]) for k in range(50, 300))
    assert mismatches > 50                        # caught on many days, not by chance
