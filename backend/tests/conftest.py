import pytest

from app.config import set_overrides


@pytest.fixture(autouse=True)
def _reset_overrides():
    set_overrides({})
    yield
    set_overrides({})


@pytest.fixture(autouse=True)
def _offline_export_enrichment(monkeypatch):
    """Export enrichment calls TradingView/Nasdaq/Yahoo; keep tests offline."""
    def stub(signal, bars, **kw):
        from app.providers.enrich import big_moves

        return {"profile": None, "short": None, "etf": None, "unavailable": ["profile", "short_interest", "sector_etf"],
                "big_moves": big_moves(bars, signal["signal_date"])}

    monkeypatch.setattr("app.api.build_enrichment", stub)
