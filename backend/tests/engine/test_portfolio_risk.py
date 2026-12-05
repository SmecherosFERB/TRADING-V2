import numpy as np
import pandas as pd
import pytest

from app.engine.portfolio_risk import portfolio_risk


def _prices(seed_moves: dict[str, np.ndarray]) -> dict[str, pd.Series]:
    idx = pd.bdate_range("2026-06-01", periods=130)
    return {k: pd.Series(100 * np.exp(np.cumsum(v)), index=idx) for k, v in seed_moves.items()}


def test_volatility_risk_shares_and_correlated_buy_warning():
    rng = np.random.default_rng(7)
    common = rng.normal(0, 0.02, 130)
    prices = _prices({"AAA": common + rng.normal(0, 0.003, 130),          # moves with BBB
                      "BBB": common + rng.normal(0, 0.003, 130),
                      "CCC": rng.normal(0, 0.02, 130)})                    # independent
    held = [{"symbol": "AAA", "market": "stocks", "value": 2000.0}, {"symbol": "CCC", "market": "stocks", "value": 2000.0}]
    buys = [{"signal_id": 7, "symbol": "BBB", "market": "stocks", "value": 1000.0}]
    out = portfolio_risk(held, buys, prices, capital=10000)
    assert 0 < out["vol_pct"] < 20
    shares = {p["symbol"]: p["risk_share"] for p in out["positions"]}
    assert sum(shares.values()) == pytest.approx(1.0)
    w = out["candidates"][0]
    assert w["symbol"] == "BBB" and w["with"] == "AAA" and w["corr"] > 0.9 and w["warn"] is True
    assert out["vol_with_buys_pct"] > out["vol_pct"]


def test_shorts_offset_longs_and_missing_history_is_reported():
    rng = np.random.default_rng(3)
    m = rng.normal(0, 0.02, 130)
    prices = _prices({"LONG": m, "HEDGE": m})
    out = portfolio_risk([{"symbol": "LONG", "market": "stocks", "value": 3000.0},
                          {"symbol": "HEDGE", "market": "stocks", "value": -3000.0},
                          {"symbol": "NEW", "market": "stocks", "value": 500.0}], [], prices, capital=10000)
    assert out["vol_pct"] == pytest.approx(0.0, abs=0.5)               # a perfect hedge has almost no risk
    assert out["missing"] == ["NEW"]


def test_empty_portfolio():
    out = portfolio_risk([], [], {}, capital=10000)
    assert out["vol_pct"] == 0 and out["positions"] == [] and out["candidates"] == []


def test_a_single_holding_uses_its_own_volatility():
    rng = np.random.default_rng(5)
    prices = _prices({"ONE": rng.normal(0, 0.02, 130)})
    out = portfolio_risk([{"symbol": "ONE", "market": "stocks", "value": 5000.0}], [], prices, capital=10000)
    daily = np.log(prices["ONE"]).diff().dropna().iloc[-126:].std()
    assert out["vol_pct"] == pytest.approx(50 * daily * np.sqrt(252), rel=0.05)
    assert out["positions"][0]["risk_share"] == pytest.approx(1.0)
