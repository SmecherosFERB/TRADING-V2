"""Portfolio risk of open positions (and today's BUYs): volatility, risk shares, and correlation warnings.

Covariance: Ledoit-Wolf shrinkage toward the average correlation (PyPortfolioOpt), which is steadier than the sample covariance on the ~6 months of
daily data used here. Information only: sizing is unchanged (a sizing rule needs its own pre-registered test).
"""
from __future__ import annotations

import math

import numpy as np
import pandas as pd

LOOKBACK = 126       # trading days of history
MIN_DAYS = 60        # fewer common days than this → not enough to judge
WARN_CORR = 0.8      # a BUY this correlated with a holding adds the same bet twice
PERIODS = 252        # stocks and crypto aligned on common (business) days


def _cov(prices: pd.DataFrame) -> pd.DataFrame:
    from pypfopt.risk_models import CovarianceShrinkage

    if prices.shape[1] < 2:  # shrinkage needs at least two assets
        return np.log(prices).diff().dropna().cov() * PERIODS
    return CovarianceShrinkage(prices, frequency=PERIODS).ledoit_wolf(shrinkage_target="constant_correlation")


def _vol(weights: pd.Series, cov: pd.DataFrame) -> float:
    w = weights.reindex(cov.index).fillna(0.0).to_numpy()
    var = float(w @ cov.to_numpy() @ w)
    return math.sqrt(max(var, 0.0))


def portfolio_risk(held: list[dict], buys: list[dict], prices: dict[str, pd.Series], capital: float) -> dict:
    """`held` / `buys`: {symbol, value (negative for shorts), …}; `prices`: close series by symbol."""
    empty = {"vol_pct": 0.0, "vol_with_buys_pct": 0.0, "positions": [], "candidates": [], "missing": [], "days": 0}
    if not held and not buys:
        return empty
    names = list(dict.fromkeys([h["symbol"] for h in held] + [b["symbol"] for b in buys]))
    have = {n: prices[n].dropna() for n in names if n in prices and prices[n] is not None and len(prices[n].dropna())}
    missing = [n for n in names if n not in have]
    if not have:
        return {**empty, "missing": missing}
    frame = pd.DataFrame(have).dropna().iloc[-(LOOKBACK + 1):]
    if len(frame) < MIN_DAYS:
        return {**empty, "missing": names, "days": len(frame)}
    cov = _cov(frame)
    corr = np.log(frame).diff().dropna().corr()
    w_held = pd.Series({h["symbol"]: h["value"] / capital for h in held if h["symbol"] in have}, dtype=float)
    w_all = w_held.add(pd.Series({b["symbol"]: b["value"] / capital for b in buys if b["symbol"] in have}, dtype=float),
                       fill_value=0.0)
    vol = _vol(w_held, cov) if len(w_held) else 0.0
    positions = []
    if vol > 0:
        marginal = cov.reindex(index=w_held.index, columns=w_held.index).to_numpy() @ w_held.to_numpy()
        contrib = w_held.to_numpy() * marginal / vol**2
        positions = [{"symbol": s, "weight": float(w), "risk_share": float(c)}
                     for s, w, c in zip(w_held.index, w_held.to_numpy(), contrib, strict=True)]
        positions.sort(key=lambda p: -p["risk_share"])
    candidates = []
    for b in buys:
        if b["symbol"] not in have or not len(w_held):
            continue
        others = [s for s in w_held.index if s != b["symbol"]]
        if not others:
            continue
        best = max(others, key=lambda s: corr.loc[b["symbol"], s])
        c = float(corr.loc[b["symbol"], best])
        candidates.append({"signal_id": b.get("signal_id"), "symbol": b["symbol"], "with": best, "corr": c,
                           "warn": c >= WARN_CORR})
    return {"vol_pct": round(vol * 100, 2), "vol_with_buys_pct": round(_vol(w_all, cov) * 100, 2),
            "positions": positions, "candidates": candidates, "missing": missing, "days": len(frame)}
