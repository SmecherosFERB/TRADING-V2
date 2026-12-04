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
    p, _ = build_plan(_cand(), _regime(), 10_000, 1.0)
    risk = p.entry - p.stop
    assert p.entry == 100.0
    assert p.target_2r == pytest.approx(100 + 2 * risk)
    assert p.target_3r == pytest.approx(100 + 3 * risk)
    assert p.qty > 0 and p.risk_amount <= 100.0 + 1e-9


def _reg(entries):
    return RegimeResult("stocks", date(2026, 12, 1), 45, "Neutral", 32.0, entries, "high", {})


def test_reduced_regime_halves_risk():
    from app.engine.plan import effective_risk_pct

    assert effective_risk_pct(1.0, "reduced") == 0.5
    assert effective_risk_pct(1.0, "no") == 0.5
    assert effective_risk_pct(1.0, "yes") == 1.0
    p, sizing = build_plan(_cand(entry=100, low=96, atr=2), _reg("reduced"), 10_000, 1.0)
    assert p.risk_amount <= 50.0 + 1e-9 and sizing["effective_risk_pct"] == 0.5


def test_build_plan_returns_sizing():
    _, sizing = build_plan(_cand(), _regime(80.0), 10_000, 1.0)
    assert sizing == {"capital": 10_000, "risk_pct": 1.0, "effective_risk_pct": 1.0, "exposure_ceiling": 80.0,
                      "entries": "yes"}


def test_resize_uses_current_settings():
    from app.engine.plan import resize

    sig = {"market": "stocks", "entry": 28.0, "stop": 23.87,
           "sizing": {"capital": 10_000, "risk_pct": 1.0, "effective_risk_pct": 1.0, "exposure_ceiling": 29.0,
                      "entries": "yes"}}
    now = resize(sig, {"capital": 1000, "risk_pct": 2.0})
    assert now["qty"] == 4 and now["effective_risk_pct"] == 2.0
    assert now["risk_amount"] == pytest.approx(4 * 4.13, abs=0.01)


def test_resize_tiny_capital_and_zero_risk():
    from app.engine.plan import resize

    sig = {"market": "stocks", "entry": 28.0, "stop": 28.0, "sizing": None}
    assert resize(sig, {"capital": 1000, "risk_pct": 2.0})["qty"] == 0
    sig2 = {"market": "stocks", "entry": 500.0, "stop": 400.0, "sizing": None}
    assert resize(sig2, {"capital": 10, "risk_pct": 1.0})["qty"] == 0



def test_short_plan_levels_and_half_risk():
    from dataclasses import replace

    c = replace(_cand(entry=100.0, low=104.0, atr=2.0), direction="short")  # structure = recent high 104
    reg = RegimeResult("stocks", date(2026, 12, 1), 30.0, "Risk-off", 80.0, "no", "high", {})
    plan, sizing = build_plan(c, reg, 10000, 1.0)
    assert plan.stop == pytest.approx(104.0 * 1.001)
    risk = plan.stop - 100.0
    assert plan.target_2r == pytest.approx(100.0 - 2 * risk) and plan.target_3r == pytest.approx(100.0 - 3 * risk)
    assert sizing["effective_risk_pct"] == pytest.approx(0.5)  # shorts: × plan.short_risk_mult
    assert plan.risk_amount <= 50.0 + 1e-6 and plan.qty > 0


def test_short_half_risk_again_in_reduced_regime():
    from app.engine.plan import effective_risk_pct

    assert effective_risk_pct(1.0, "reduced", "short") == pytest.approx(0.25)
    assert effective_risk_pct(1.0, "no", "short") == pytest.approx(0.5)
    assert effective_risk_pct(1.0, "reduced") == pytest.approx(0.5)


def test_short_exposure_cap_is_mirrored_in_a_weak_market():
    from dataclasses import replace

    from app.engine.regime_common import classify

    zone, exposure, entries = classify(11.0, "high")                   # Risk-off: longs capped at 0%
    assert exposure == 0
    reg = RegimeResult("crypto", date(2026, 12, 3), 11.0, zone, exposure, entries, "high", {})
    c = replace(_cand(entry=100.0, low=104.0, atr=2.0, market="crypto"), direction="short")
    plan, sizing = build_plan(c, reg, 10000, 1.0)
    assert plan.qty > 0 and sizing["exposure_ceiling"] == 100.0       # a weak market is the short's best case
    long_plan, _ = build_plan(_cand(market="crypto"), reg, 10000, 1.0)
    assert long_plan.qty == 0                                          # longs stay capped
