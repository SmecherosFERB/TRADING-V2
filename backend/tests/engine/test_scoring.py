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
    from app.config import set_overrides

    set_overrides({"odds.shrink_k": 0})  # the pre-shrinkage rule
    assert pick_odds(odds(12), odds(100), "stocks").n == 12
    assert pick_odds(odds(5), odds(40), "stocks").n == 40
    assert pick_odds(odds(5), odds(20), "stocks") is None
    assert pick_odds(odds(5), None, "stocks") is None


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


def test_blend_odds_weights_symbol_by_sample():
    from app.engine.scoring import blend_odds

    sym = OddsResult(n=9, win_rate=0.78, avg_r=1.6, expectancy=1.04, low_sample=True)
    uni = OddsResult(n=1626, win_rate=0.42, avg_r=1.6, expectancy=0.10, low_sample=False, bucket="all")
    b = blend_odds(sym, uni, 20)
    w = 9 / 29
    assert b.win_rate == pytest.approx(w * 0.78 + (1 - w) * 0.42)
    assert b.expectancy == pytest.approx(w * 1.04 + (1 - w) * 0.10)
    assert b.bucket == "all" and b.n == 1626
    assert blend_odds(None, uni, 20).expectancy == pytest.approx(0.10)
    assert blend_odds(sym, None, 20) is None  # 9 < min_cases and no universe prior


def test_pick_odds_uses_blend_only_when_k_set():
    from app.config import set_overrides

    sym, uni = odds(12, exp=1.0), odds(100, exp=0.1)
    set_overrides({"odds.shrink_k": 0})
    assert pick_odds(sym, uni, "stocks").expectancy == 1.0
    set_overrides({"odds.shrink_k": 12})
    assert pick_odds(sym, uni, "stocks").expectancy == pytest.approx(0.55)


def test_market_state_gate():
    from app.config import set_overrides
    from app.engine.scoring import apply_gate

    bad = OddsResult(n=40, win_rate=0.4, avg_r=1.5, expectancy=-0.05, low_sample=False, bucket="bear")
    assert apply_gate("confirmed", ["ok"], bad, "stocks") == ("confirmed", ["ok"])  # gate off by default
    set_overrides({"odds.require_positive_bucket": True})
    status, reasons = apply_gate("confirmed", ["ok"], bad, "stocks")
    assert status == "watch" and reasons[-1] == "This setup has lost money in this market state (-0.05R over 40 cases)"
    assert apply_gate("confirmed", ["ok"], OddsResult(n=10, win_rate=0.3, avg_r=1, expectancy=-0.5, low_sample=True), "stocks")[0] == "confirmed"



def test_short_score_mirrors_strength_and_regime():
    from dataclasses import replace

    c = replace(cand(), direction="short")
    weak = regime(20.0, entries="no")
    s_short, br = score_signal(c, 0.1, odds(20, exp=0.6), weak, "stocks", direction="short")
    assert br["relative_strength"] == pytest.approx(0.9 * 20) and br["regime"] == pytest.approx(0.8 * 15)


def test_short_status_and_action_by_regime():
    from app.engine.scoring import base_action

    good = odds(20, exp=0.4)
    st, _ = decide_status(80, good, regime(20, entries="no"), [], direction="short")
    assert st == "confirmed" and base_action(st, 80, good, "no", "short") == "short"
    st, reasons = decide_status(80, good, regime(50, entries="reduced"), [], direction="short")
    assert st == "watch" and base_action(st, 80, good, "reduced", "short") == "short_half"
    st, reasons = decide_status(80, good, regime(80, entries="yes"), [], direction="short")
    assert st == "watch" and "Market too strong for shorts" in reasons
    assert base_action(st, 80, good, "yes", "short") == "wait"



def test_blend_treats_small_universe_as_missing():
    from app.engine.scoring import blend_odds

    small = OddsResult(n=5, win_rate=0.8, avg_r=2, expectancy=1.2, low_sample=True, bucket="bull")
    assert blend_odds(None, small, 40) is None
    assert blend_odds(odds(12, exp=0.4), small, 40).expectancy == 0.4  # symbol alone, it has ≥ min_cases


@pytest.fixture
def crypto_defaults(monkeypatch):
    """defaults.yaml with crypto-only values for the settings the labs may change."""
    import copy

    from app import config

    d = copy.deepcopy(config.load_defaults())
    d["crypto_overrides"].update({"scoring": {"weights": {"setup": 100, "relative_strength": 0, "history": 0,
                                                          "liquidity": 0, "regime": 0}},
                                  "odds": {"shrink_k": 0, "require_positive_bucket": True},
                                  "plan": {"exit_mode": "fixed"}})
    monkeypatch.setattr(config, "load_defaults", lambda: d)
    config.set_overrides({})
    yield
    config.set_overrides({})


def test_crypto_overrides_change_crypto_only(crypto_defaults):
    from app.engine.scoring import apply_gate

    c = Candidate("X", "crypto", "vcp", date(2026, 12, 1), "buy_stop", 100, 95, 2, 0.5, {}, 1e9)
    s_crypto, br = score_signal(c, 1.0, odds(100, 0.6), regime(), "crypto")
    assert s_crypto == 50.0 and br["relative_strength"] == 0
    s_stock, _ = score_signal(cand(quality=0.5), 1.0, odds(100, 0.6), regime(), "stocks")
    assert s_stock > 50
    sym, uni = odds(12, exp=1.0), odds(100, exp=0.1)
    assert pick_odds(sym, uni, "crypto").expectancy == 1.0               # crypto: k = 0 → symbol's own odds
    assert pick_odds(sym, uni, "stocks").expectancy < 1.0                # stocks: blended (k = 40)
    bad = OddsResult(n=40, win_rate=0.4, avg_r=1.5, expectancy=-0.05, low_sample=False, bucket="bear")
    assert apply_gate("confirmed", [], bad, "crypto")[0] == "watch"
    assert apply_gate("confirmed", [], bad, "stocks")[0] == "confirmed"


def test_exit_mode_per_market(crypto_defaults, monkeypatch):
    from app.config import set_overrides
    from app.engine import odds as odds_mod
    from tests.engine.setups.helpers import random_walk

    set_overrides({"strategies.pullback.crypto.plan.exit_mode": "fixed"})  # the strategy's own exit rule per market
    seen = []
    real = odds_mod.exit_kwargs
    monkeypatch.setattr(odds_mod, "exit_kwargs", lambda mode, *a, **k: seen.append(mode) or real(mode, *a, **k))
    b = random_walk(400, seed=3)
    odds_mod._trades(b, "pullback", "crypto", 5)
    odds_mod._trades(b, "pullback", "stocks", 5)
    assert seen == ["fixed", "partial_trail"]
