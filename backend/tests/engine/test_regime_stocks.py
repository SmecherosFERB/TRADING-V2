import re
from datetime import date
from pathlib import Path

import pytest
import responses

from app.engine.regime_common import classify, weighted
from app.engine.regime_stocks import compute_stock_regime, distribution_days, ftd_component
from app.providers import macro
from tests.factories import make_bars

FIX = Path(__file__).parent.parent / "fixtures"


def test_classify_boundaries():
    assert classify(72, "high") == ("Risk-on", pytest.approx(75.2), "yes")
    zone, _, entries = classify(48, "high")
    assert zone == "Neutral" and entries == "reduced"
    assert classify(70, "low")[2] == "reduced"
    assert classify(65, "high")[0] == "Risk-on"
    assert classify(44.9, "high")[0] == "Cautious"
    assert classify(29, "high") == ("Risk-off", pytest.approx(6.4), "no")
    assert classify(10, "high")[1] == 0


def test_weighted_renormalizes_and_flags_confidence():
    comps = {
        "trend": {"score": 80.0, "weight": 25},
        "vix": {"score": 40.0, "weight": 10},
        "ftd": {"score": None, "weight": 10},
    }
    score, conf = weighted(comps)
    assert score == pytest.approx((80 * 25 + 40 * 10) / 35)
    assert conf == "medium"
    comps["trend"]["score"] = None
    assert weighted(comps)[1] == "low"


def _dd_series():
    closes = [100 * (1.001**i) for i in range(40)]
    vols = [1e6] * 40
    for d in range(25):
        prev = closes[-1]
        if d in (0, 8, 14, 20):
            closes.append(prev * 0.995)
            vols.append(2e6)
        elif d == 1:
            closes.append(prev * 1.06)  # invalidates the DD of day 0 (>= +5%)
            vols.append(1e6)
        else:
            closes.append(prev * 1.001)
            vols.append(1e6)
    return make_bars(closes, vols)


def test_distribution_day_count_and_invalidation():
    assert distribution_days(_dd_series()) == 3


def _correction(ftd: bool):
    closes = [100 * (1.002**i) for i in range(300)]
    for _ in range(20):
        closes.append(closes[-1] * 0.992)
    vols = [1e6] * len(closes)
    moves = [0.005, 0.003, 0.002, 0.015 if ftd else 0.005, 0.002, 0.001]
    for i, m in enumerate(moves):
        closes.append(closes[-1] * (1 + m))
        vols.append(2e6 if i == 3 else 1e6)
    return make_bars(closes, vols)


def test_ftd_detected_after_correction():
    assert ftd_component(_correction(ftd=True)) == 70
    assert ftd_component(_correction(ftd=False)) == 0


def test_ftd_full_score_when_no_correction():
    assert ftd_component(make_bars([100 * 1.001**i for i in range(300)])) == 100


def test_missing_components_renormalize_and_lower_confidence():
    r = compute_stock_regime(None, None, None, None, None, as_of=date(2026, 12, 1))
    assert r.confidence == "low" and r.entries != "yes"
    vix = make_bars([14] * 30).close
    r = compute_stock_regime(None, None, None, None, vix, as_of=date(2026, 12, 1))
    assert r.components["vix"]["score"] == 100
    assert r.confidence == "low" and r.entries in ("reduced", "no")


@responses.activate
def test_full_regime_from_fixtures():
    responses.add(responses.GET, macro.BREADTH_URL, body=(FIX / "breadth.csv").read_text())
    responses.add(responses.GET, macro.UPTREND_URL, body=(FIX / "uptrend.csv").read_text())
    responses.add(responses.GET, re.compile(r"https://fred\.stlouisfed\.org/.*"),
                  body=(FIX / "fred_vix.csv").read_text())
    up = make_bars([100 * 1.001**i for i in range(300)])
    r = compute_stock_regime(macro.fetch_breadth(), macro.fetch_uptrend(), up, up, macro.fetch_vix(),
                             as_of=date(2026, 12, 1))
    assert 0 <= r.score <= 100
    assert all(c["score"] is not None for c in r.components.values())
    assert r.components["trend"]["score"] == 100
    assert r.confidence == "high"
    assert r.market == "stocks"
    assert all(isinstance(c["detail"], str) and c["detail"] for c in r.components.values())


def test_component_details_are_english():
    r = compute_stock_regime(None, None, None, None, None, as_of=date(2026, 12, 1))
    assert r.components["vix"]["detail"] == "VIX unavailable"
    assert r.components["trend"]["detail"] == "Indexes unavailable"
