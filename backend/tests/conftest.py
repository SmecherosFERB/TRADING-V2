import copy

import pytest

from app.config import set_overrides


@pytest.fixture(autouse=True)
def _reset_overrides():
    set_overrides({})
    yield
    set_overrides({})


@pytest.fixture(autouse=True)
def _signals_with_money(request, monkeypatch):
    """As shipped, the portfolios hold all the money and the signal strategies get none. Most tests are about what
    happens when signals do trade: they run with the allocation of before 2026-12-23. Tests of the defaults themselves
    are marked `shipped`."""
    if "shipped" in request.keywords:
        return
    from app import config

    base = copy.deepcopy(config.load_defaults())
    for s in ("pullback", "high52", "momentum_burst"):
        base["strategies"][s]["money"] = True
    base["strategies"]["core_book"]["capital_pct"] = 30
    base["strategies"]["momentum_portfolio"]["markets"]["crypto"] = True
    monkeypatch.setattr(config, "load_defaults", lambda: base)
    set_overrides({})


@pytest.fixture(autouse=True)
def _fresh_breakers_and_no_retry_pause(monkeypatch):
    from app.providers import base

    base.BREAKERS.clear()
    monkeypatch.setattr("app.engine.pipeline.RETRY_PAUSE", 0)
    yield
    base.BREAKERS.clear()


@pytest.fixture(autouse=True)
def _offline_export_enrichment(monkeypatch):
    """Export enrichment calls TradingView/Nasdaq/Yahoo; keep tests offline."""
    def stub(signal, bars, **kw):
        from app.providers.enrich import big_moves

        return {"profile": None, "short": None, "etf": None, "unavailable": ["profile", "short_interest", "sector_etf"],
                "big_moves": big_moves(bars, signal["signal_date"])}

    monkeypatch.setattr("app.api.build_enrichment", stub)


@pytest.fixture(autouse=True)
def _no_name_lookups(monkeypatch):
    """Full-name lookups call TradingView / CoinGecko; keep tests offline (tests that need names patch these)."""
    monkeypatch.setattr("app.api.lookup_name", lambda symbol, market: None)
    monkeypatch.setattr("app.engine.pipeline.lookup_name", lambda symbol, market: None)
