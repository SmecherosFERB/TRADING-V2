from datetime import date, timedelta

import pytest

from app.engine.regime_crypto import (
    alt_breadth_component,
    compute_crypto_regime,
    dominance_component,
    funding_component,
)
from tests.factories import make_bars

AS_OF = date(2026, 12, 1)


def _rising(n=400, g=1.002):
    return make_bars([100 * g**i for i in range(n)], freq="D", start="2025-10-01")


def test_funding_mapping():
    assert funding_component({"BTC": -0.0001}) == 70
    assert funding_component({"BTC": 0.00005}) == 100
    assert funding_component({"BTC": 0.0004}) == pytest.approx(30)
    assert funding_component({"BTC": 0.001}) == 0
    assert funding_component({}) is None


def test_dominance_needs_history():
    assert dominance_component([(AS_OF, 55.0)], btc_trend=100, as_of=AS_OF) is None
    hist = [(AS_OF - timedelta(days=7), 58.0), (AS_OF, 56.0)]
    assert dominance_component(hist, btc_trend=100, as_of=AS_OF) == 80
    assert dominance_component(hist, btc_trend=25, as_of=AS_OF) == 20


def test_alt_breadth_requires_10_alts():
    alts = {f"A{i}": _rising() for i in range(9)}
    assert alt_breadth_component(alts) is None
    alts["A9"] = _rising()
    assert alt_breadth_component(alts) == 100


def test_crypto_regime_bull_case():
    alts = {f"A{i}": _rising() for i in range(15)}
    hist = [(AS_OF - timedelta(days=7), 58.0), (AS_OF, 56.0)]
    r = compute_crypto_regime(_rising(), alts, hist, {"BTC": 0.00005}, as_of=AS_OF)
    assert r.zone == "Risk-on"
    assert r.market == "crypto"
    assert r.confidence == "high"
    assert set(r.components) == {"btc_trend", "alt_breadth", "dominance", "funding", "drawdown_vol", "momentum"}


def test_crypto_regime_without_btc_is_low_confidence():
    alts = {f"A{i}": _rising() for i in range(15)}
    r = compute_crypto_regime(None, alts, [], {}, as_of=AS_OF)
    assert r.confidence == "low"
    assert r.entries != "yes"
