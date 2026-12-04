"""Crypto core trend: hold BTC / ETH while their own trend is up, cash otherwise, sized by volatility (CTA-style).

Rule fixed in docs/superpowers/specs/2026-12-04-crypto-core-trend-design.md. Pure functions on close series.
"""
from __future__ import annotations

import math

import numpy as np
import pandas as pd

HORIZONS = (20, 60, 125)
VOL_TARGET = 0.5     # annualised volatility each coin is scaled to (at most fully invested in its half)
VOL_WINDOW = 60
BAND = 0.10          # trade only when a weight differs by at least this much
COST = 0.002         # per unit of traded value
PERIODS = 365        # crypto trades every day


def trend_fraction(close: pd.Series, horizons=HORIZONS) -> pd.Series:
    """Share of horizons with a positive return (0, 1/3, 2/3, 1); NaN until the longest horizon has data."""
    votes = pd.concat([(close / close.shift(h) - 1 > 0).astype(float).where(close.shift(h).notna()) for h in horizons],
                      axis=1)
    return votes.mean(axis=1, skipna=False)


def annual_vol(close: pd.Series, window: int = VOL_WINDOW) -> pd.Series:
    return np.log(close).diff().rolling(window, min_periods=window).std() * math.sqrt(PERIODS)


def target_weights(closes: dict[str, pd.Series], horizons=HORIZONS, vol_target: float = VOL_TARGET,
                   vol_window: int = VOL_WINDOW) -> pd.DataFrame:
    """Daily target weight per coin (fractions of the core budget): 1/N × trend fraction × min(1, target / vol)."""
    n = len(closes)
    cols = {}
    for name, c in closes.items():
        scale = (vol_target / annual_vol(c, vol_window)).clip(upper=1.0)
        cols[name] = (trend_fraction(c, horizons) * scale / n)
    return pd.DataFrame(cols).sort_index()


def backtest(closes: dict[str, pd.Series], targets: pd.DataFrame, cost: float = COST, band: float = BAND,
             rebalance_days: pd.DatetimeIndex | None = None) -> tuple[pd.Series, int]:
    """Equity (start 1.0) holding coins + cash. The target seen at a close is traded at the next close; a trade
    happens when any coin's weight differs from its target by ≥ `band` (or on `rebalance_days`, if given)."""
    px = pd.DataFrame(closes).reindex(targets.index).ffill()
    tg = targets.reindex(px.index)
    names = list(px.columns)
    units = dict.fromkeys(names, 0.0)
    cash, trades = 1.0, 0
    equity = []
    prev_target = None
    for i, day in enumerate(px.index):
        prices = px.loc[day]
        value = cash + sum(units[n] * prices[n] for n in names if units[n])
        if prev_target is not None and value > 0 and not prev_target.isna().any():
            w_now = {n: units[n] * prices[n] / value for n in names}
            due = (rebalance_days is not None and day in rebalance_days) or \
                any(abs(prev_target[n] - w_now[n]) >= band for n in names)
            if due:
                traded = sum(abs(prev_target[n] - w_now[n]) for n in names) * value
                if traded > 0:
                    value -= traded * cost
                    for n in names:
                        units[n] = prev_target[n] * value / prices[n]
                    cash = value - sum(units[n] * prices[n] for n in names)
                    trades += 1
        equity.append(value)
        prev_target = tg.iloc[i]
    return pd.Series(equity, index=px.index), trades


def perf_stats(equity: pd.Series, periods: int = PERIODS) -> dict:
    eq = equity.dropna()
    if len(eq) < 2 or eq.iloc[0] <= 0:
        return {"cagr": None, "sharpe": None, "max_drawdown": None, "days": len(eq)}
    ret = eq.pct_change().dropna()
    years = len(ret) / periods
    cagr = (eq.iloc[-1] / eq.iloc[0]) ** (1 / years) - 1 if years > 0 else None
    sd = ret.std()
    sharpe = float(ret.mean() / sd * math.sqrt(periods)) if sd > 0 else None
    dd = float((eq / eq.cummax() - 1).min())
    return {"cagr": cagr, "sharpe": sharpe, "max_drawdown": dd, "days": len(eq)}


def current_targets(closes: dict[str, pd.Series]) -> dict[str, dict]:
    """Today's votes, volatility and target weight per coin (for the app)."""
    w = target_weights(closes)
    out = {}
    for name, c in closes.items():
        c = c.dropna()
        votes = [bool(c.iloc[-1] > c.iloc[-1 - h]) if len(c) > h else None for h in HORIZONS]
        vol = annual_vol(c).iloc[-1]
        weight = w[name].dropna()
        prev = float(weight.iloc[-2]) if len(weight) > 1 else None
        out[name] = {"as_of": c.index[-1].date().isoformat(), "close": float(c.iloc[-1]), "votes": votes,
                     "horizons": list(HORIZONS), "vol": None if pd.isna(vol) else float(vol),
                     "weight": float(weight.iloc[-1]) if len(weight) else None, "prev_weight": prev}
    return out
