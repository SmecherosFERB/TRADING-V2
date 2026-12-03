from datetime import date

import pytest

from app.engine.scoring import decide_status, pick_odds, score_signal
from app.models import Candidate, OddsResult, RegimeResult


def odds(n, exp=0.5):
    return OddsResult(n=n, win_rate=0.5, avg_r=1.5, expectancy=exp, low_sample=n < 10)


def regime(score=80.0, entries="yes"):
    return RegimeResult("stocks", date(2026, 12, 1), score, "Risk-on", 80.0, entries, "high", {})


def cand(quality=1.0, dv=1e9, market="stocks"):
    return Candidate("X", market, "vcp", date(2026, 12, 1), "buy_stop", 100, 95, 2, quality, {}, dv)


def test_pick_odds_prefers_symbol_then_setup():
    assert pick_odds(odds(12), odds(100)).n == 12
    assert pick_odds(odds(5), odds(40)).n == 40
    assert pick_odds(odds(5), odds(20)) is None
    assert pick_odds(odds(5), None) is None


def test_score_max_is_100_without_sentiment():
    s, br = score_signal(cand(), 1.0, odds(20, exp=0.6), regime(100), "stocks")
    assert s == pytest.approx(100.0)
    assert set(br) == {"setup", "relative_strength", "history", "liquidity", "regime", "sentiment"}
    assert br["sentiment"] == 0


def test_score_components():
    s, br = score_signal(cand(quality=0.5, dv=35e6), 0.5, None, regime(60), "stocks")
    assert br["setup"] == pytest.approx(15)
    assert br["relative_strength"] == pytest.approx(10)
    assert br["history"] == 0
    assert br["liquidity"] == pytest.approx(5)
    assert br["regime"] == pytest.approx(9)
    assert s == pytest.approx(39.0)


def test_crypto_liquidity_scale():
    _, br = score_signal(cand(dv=55e6, market="crypto"), 0.5, None, regime(), "crypto")
    assert br["liquidity"] == pytest.approx(5)


def test_status_confirmed():
    st, reasons = decide_status(75, odds(20), regime(), [])
    assert st == "confirmed" and reasons


def test_status_watch_when_regime_reduced():
    st, reasons = decide_status(75, odds(20), regime(entries="reduced"), [])
    assert st == "watch" and any("regime" in r.lower() for r in reasons)


def test_status_watch_when_low_sample():
    st, reasons = decide_status(80, None, regime(), [])
    assert st == "watch" and any("sample" in r.lower() for r in reasons)


def test_status_no_buy_on_negative_expectancy():
    st, reasons = decide_status(85, odds(20, exp=-0.1), regime(), [])
    assert st == "no_buy"


def test_status_no_buy_on_veto_or_closed_regime():
    assert decide_status(85, odds(20), regime(), ["Earnings in 3 days"])[0] == "no_buy"
    assert decide_status(85, odds(20), regime(entries="no"), [])[0] == "no_buy"


def test_low_score_dropped():
    assert decide_status(45, odds(20), regime(), []) == (None, [])


def test_score_includes_sentiment():
    base, _ = score_signal(cand(), 1.0, odds(20, exp=0.6), regime(100), "stocks")
    s, br = score_signal(cand(), 1.0, odds(20, exp=0.6), regime(100), "stocks", sentiment=-10)
    assert s == base - 10 and br["sentiment"] == -10


def test_base_action_mapping():
    from app.engine.scoring import base_action

    assert base_action("confirmed", 80, odds(20), "yes") == "buy"
    assert base_action("watch", 75, odds(20, exp=0.3), "reduced") == "buy_half"
    assert base_action("watch", 60, odds(20), "reduced") == "wait"
    assert base_action("watch", 75, None, "reduced") == "wait"
    assert base_action("no_buy", 80, odds(20), "no") == "skip"
