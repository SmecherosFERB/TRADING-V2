import pandas as pd
import pytest

from app.engine.insights import expectancy_ci, insights, wilson
from tests.factories import make_bars


def sig(**kw):
    s = {"market": "stocks", "signal_date": "2026-12-01", "entry": 10.31, "stop": 8.85, "target_2r": 13.23,
         "odds_symbol": {"n": 9, "win_rate": 0.78, "expectancy": 1.04, "mc_target_first": 0.37,
                         "cases": [{"r": r} for r in (2.0, 2.0, 2.0, -1.0, 0.8, 2.0, 2.0, 0.7, -1.0)]},
         "odds_setup": {"n": 1626, "win_rate": 0.42, "expectancy": 0.10}}
    s.update(kw)
    return s


def bars(high=12.55):
    b = make_bars([10.0] * 300)
    b.index = pd.bdate_range(end="2026-12-01", periods=300, name="date")
    b.iloc[-100, b.columns.get_loc("high")] = high
    return b


def test_wilson_bounds():
    for wins, n in ((0, 3), (3, 3), (7, 9)):
        lo, hi = wilson(wins, n)
        assert 0 <= lo <= hi <= 1
    lo, hi = wilson(7, 9)
    assert lo == pytest.approx(0.45, abs=0.02) and hi == pytest.approx(0.94, abs=0.02)
    assert wilson(0, 0) is None


def test_expectancy_ci():
    assert expectancy_ci([1.0, 2.0]) is None
    lo, hi = expectancy_ci([2.0, 2.0, 2.0, -1.0, 0.8, 2.0, 2.0, 0.7, -1.0])
    assert lo < 1.06 < hi


def test_mc_mismatch_warning():
    cases = [{"state": s, "r": r} for s, r in (("target", 2), ("target", 2), ("target", 2), ("stop", -1),
                                               ("expired", 0.8), ("target", 2), ("target", 2), ("expired", 0.7),
                                               ("stop", -1))]
    s = sig()
    s["odds_symbol"]["cases"] = cases
    # 5/9 = 56% hit the target first vs MC 37%: within 25 points once compared like-for-like -> no warning
    assert not any(x["code"] == "mc_mismatch" for x in insights(s, bars())["warnings"])
    s["odds_symbol"]["mc_target_first"] = 0.2
    mm = [x for x in insights(s, bars())["warnings"] if x["code"] == "mc_mismatch"]
    assert mm and "56%" in mm[0]["text"] and "20%" in mm[0]["text"]
    s["odds_symbol"]["mc_target_first"] = 0.5
    assert not any(x["code"] == "mc_mismatch" for x in insights(s, bars())["warnings"])


def test_target_above_52w_high_warning():
    w = insights(sig(target_2r=13.23), bars(high=12.55))["warnings"]
    assert any(x["code"] == "target_above_52w_high" for x in w)
    w2 = insights(sig(target_2r=12.0), bars(high=12.55))["warnings"]
    assert not any(x["code"] == "target_above_52w_high" for x in w2)


def test_wide_stop_warning():
    w = insights(sig(), None)["warnings"]
    assert any(x["code"] == "wide_stop" and "14.2%" in x["text"] for x in w)


def test_ranges_present():
    out = insights(sig(), bars())
    assert out["winrate_ci_symbol"][0] < 0.78 < out["winrate_ci_symbol"][1]
    assert out["winrate_ci_setup"][0] < 0.42 < out["winrate_ci_setup"][1]
    assert out["expectancy_ci_symbol"] is not None



def test_shelf_registration_warning():
    s = sig(context={"shelf": [{"form": "S-3ASR", "filed": "2026-11-12", "period": None}]})
    w = insights(s, None)["warnings"]
    assert any(x["code"] == "shelf_registration" and "can sell new shares" in x["text"] and "Nov 12" in x["text"]
               for x in w)



def test_no_mc_warning_for_trailing_exit_modes():
    cases = [{"r": 1.0, "state": "trail"}] * 6
    s = sig(exit_mode="partial_trail", odds_symbol={"n": 6, "win_rate": 1.0, "expectancy": 1.0, "mc_target_first": 0.40,
                                                    "cases": cases})
    assert not any(w["code"] == "mc_mismatch" for w in insights(s, None)["warnings"])


def test_wide_stop_warning_for_shorts():
    s = sig(entry=100.0, stop=114.2, target_2r=71.6, direction="short")
    assert any(w["code"] == "wide_stop" and "14.2%" in w["text"] for w in insights(s, None)["warnings"])
