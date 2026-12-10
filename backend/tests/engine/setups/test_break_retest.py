"""Break & retest (spec: docs/superpowers/specs/2026-12-10-break-retest-design.md)."""
import pytest

from app.config import get_param
from app.engine.setups import SETUPS
from tests.engine.setups.helpers import break_retest_series, mirror

LONG, SHORT = SETUPS["break_retest"], SETUPS["break_retest_short"]


def test_fires_on_the_first_retest_that_holds_the_broken_level():
    b, _ = break_retest_series()
    sig = LONG.signals(b, "stocks")
    assert sig.iloc[-1] and sig.sum() == 1


def test_the_retest_must_hold_the_level():
    b, level = break_retest_series(retest_close=118.0)          # closes back under the old high
    assert not LONG.signals(b, "stocks").iloc[-1]


def test_the_break_needs_volume():
    b, _ = break_retest_series(break_volume=1.1e6)
    assert not LONG.signals(b, "stocks").iloc[-1]


def test_only_the_first_retest_counts():
    b, _ = break_retest_series(extra_touch=True)
    assert not LONG.signals(b, "stocks").iloc[-1]
    c = LONG.candidate(b, len(b) - 1, "X", "stocks")
    assert c.checks["first_retest"] is False and c.checks["holds_level"] and c.checks["retest_touch"]


def test_candidate_buys_above_the_retest_bar_with_the_stop_under_the_structure():
    b, _ = break_retest_series()
    c = LONG.candidate(b, len(b) - 1, "X", "stocks")
    assert c.entry_type == "buy_stop" and c.direction == "long"
    assert c.entry_ref == pytest.approx(b["high"].iloc[-1] * (1 + get_param("plan.trigger_buffer")))
    assert c.structure_low == pytest.approx(b["low"].iloc[-3:].min())
    assert all(c.checks.values()) and 0 < c.quality <= 1


def test_short_is_the_mirror():
    b, _ = break_retest_series()
    m = mirror(b)
    assert SHORT.signals(m, "stocks").iloc[-1] and not LONG.signals(m, "stocks").iloc[-1]
    assert not SHORT.signals(b, "stocks").iloc[-1]
    c = SHORT.candidate(m, len(m) - 1, "X", "stocks")
    assert c.direction == "short"
    assert c.entry_ref == pytest.approx(m["low"].iloc[-1] * (1 - get_param("plan.trigger_buffer")))
    assert c.structure_low == pytest.approx(m["high"].iloc[-3:].max())   # the stop goes above the structure


def test_shipped_disabled_until_the_lab_says_otherwise():
    en = get_param("setups.enabled")
    assert en["break_retest"] is False and en["break_retest_short"] is False
