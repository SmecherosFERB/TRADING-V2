from datetime import date

import pytest

from app.engine.plan import build_plan, compute_stop, size_position
from app.models import Candidate, RegimeResult


def _regime(ceiling=80.0):
    return RegimeResult("stocks", date(2026, 12, 1), 70, "Risk-on", ceiling, "yes", "high", {})


def _cand(entry=100.0, low=96.0, atr=2.0, market="stocks"):
    return Candidate("X", market, "pullback", date(2026, 12, 1), "buy_stop", entry, low, atr, 0.8, {}, 5e7)


def test_stop_uses_structure_inside_atr_band():
    assert compute_stop(100, 96, 2) == pytest.approx(96 * 0.999)


def test_stop_clamped_to_atr_band():
    assert compute_stop(100, 80, 2) == pytest.approx(94.0)   # max 3 ATR
    assert compute_stop(100, 99.5, 2) == pytest.approx(97.0)  # min 1.5 ATR


def test_size_respects_risk_and_caps():
    assert size_position(100, 95, 10_000, 1.0, 100, "stocks") == (20, 100.0, 2000.0)
    qty, risk, value = size_position(100, 95, 10_000, 1.0, 10, "stocks")
    assert qty == 10 and value == 1000.0 and risk == 50.0


def test_size_caps_single_position_at_25pct():
    qty, _, value = size_position(100, 99, 10_000, 1.0, 100, "stocks")
    assert qty == 25 and value == 2500.0


def test_crypto_fractional_qty():
    qty, _, _ = size_position(60000, 57000, 10_000, 1.0, 100, "crypto")
    assert qty == pytest.approx(0.033333, abs=1e-6)
    assert qty != int(qty)


def test_plan_targets_are_2r_3r():
    p = build_plan(_cand(), _regime(), 10_000, 1.0)
    risk = p.entry - p.stop
    assert p.entry == 100.0
    assert p.target_2r == pytest.approx(100 + 2 * risk)
    assert p.target_3r == pytest.approx(100 + 3 * risk)
    assert p.qty > 0 and p.risk_amount <= 100.0 + 1e-9
