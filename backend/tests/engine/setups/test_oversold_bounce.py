
from app.engine.setups import SETUPS
from tests.factories import make_bars


def _bars(closes, vol=5e6):
    b = make_bars(closes, volumes=vol, freq="D")
    return b


def test_signals_after_a_sharp_three_day_drop_with_volume():
    closes = [100.0] * 60 + [95.0, 88.0, 80.0]         # −20% in 3 days (−12% after two)
    b = _bars(closes)
    sig = SETUPS["oversold_bounce"].signals(b, "crypto")
    assert sig.iloc[-1] and not sig.iloc[:-1].any()
    c = SETUPS["oversold_bounce"].candidate(b, len(b) - 1, "X", "crypto")
    assert c.entry_type == "next_open" and c.direction == "long" and c.structure_low == b["low"].iloc[-1]


def test_no_signal_on_a_small_drop_or_thin_volume():
    small = _bars([100.0] * 60 + [97.0, 94.0, 92.0])
    assert not SETUPS["oversold_bounce"].signals(small, "crypto").any()
    thin = _bars([100.0] * 60 + [92.0, 84.0, 80.0], vol=50_000)   # ~$4–5M a day
    assert not SETUPS["oversold_bounce"].signals(thin, "crypto").any()


def test_trade_rules_per_setup_and_market():
    from app.engine.odds import trade_rules

    assert trade_rules("oversold_bounce", "crypto") == {"mode": "fixed", "target_r": 1.5, "max_bars": 5}
    assert trade_rules("breakdown", "crypto") == {"mode": "trail_ema20", "target_r": 2.0, "max_bars": 20}
    assert trade_rules("pullback", "crypto") == {"mode": "trail_ema20", "target_r": 2.0, "max_bars": 20}
    assert trade_rules("pullback", "stocks")["mode"] == "partial_trail"
