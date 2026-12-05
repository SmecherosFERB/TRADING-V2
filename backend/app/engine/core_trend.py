"""Core trend: hold two assets while their own trend is up, cash otherwise, sized by volatility (CTA-style).

Crypto: BTC / ETH (docs/superpowers/specs/2026-12-04-crypto-core-trend-design.md).
Stocks: SPY / QQQ, trend measured against T-bills (BIL) and cash earning the T-bill return
(docs/superpowers/specs/2026-12-05-stock-core-trend-design.md). Pure functions on close series.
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

CONFIG = {
    "crypto": {"assets": ("BTC", "ETH"), "horizons": HORIZONS, "vol_target": VOL_TARGET, "vol_window": VOL_WINDOW,
               "band": BAND, "cost": COST, "periods": 365, "hurdle": None},
    "stocks": {"assets": ("SPY", "QQQ"), "horizons": (63, 126, 252), "vol_target": 0.15, "vol_window": 60,
               "band": 0.10, "cost": 0.001, "periods": 252, "hurdle": "BIL"},
}


def trend_fraction(close: pd.Series, horizons=HORIZONS, hurdle: pd.Series | None = None) -> pd.Series:
    """Share of horizons where the return beats the hurdle's return over the same days (0 without a hurdle):
    0, 1/3, 2/3 or 1; NaN until the longest horizon has data."""
    h_idx = None if hurdle is None else hurdle.reindex(close.index).ffill()
    votes = []
    for h in horizons:
        ret = close / close.shift(h) - 1
        bar = 0.0 if h_idx is None else h_idx / h_idx.shift(h) - 1
        votes.append((ret > bar).astype(float).where(close.shift(h).notna()))
    return pd.concat(votes, axis=1).mean(axis=1, skipna=False)


def annual_vol(close: pd.Series, window: int = VOL_WINDOW, periods: int = PERIODS) -> pd.Series:
    return np.log(close).diff().rolling(window, min_periods=window).std() * math.sqrt(periods)


def target_weights(closes: dict[str, pd.Series], horizons=HORIZONS, vol_target: float = VOL_TARGET,
                   vol_window: int = VOL_WINDOW, hurdle: pd.Series | None = None, periods: int = PERIODS
                   ) -> pd.DataFrame:
    """Daily target weight per asset (fractions of the core budget): 1/N × trend fraction × min(1, target / vol)."""
    n = len(closes)
    cols = {}
    for name, c in closes.items():
        scale = (vol_target / annual_vol(c, vol_window, periods)).clip(upper=1.0)
        cols[name] = (trend_fraction(c, horizons, hurdle) * scale / n)
    return pd.DataFrame(cols).sort_index()


def backtest(closes: dict[str, pd.Series], targets: pd.DataFrame, cost: float = COST, band: float = BAND,
             rebalance_days: pd.DatetimeIndex | None = None, cash: pd.Series | None = None) -> tuple[pd.Series, int]:
    """Equity (start 1.0) holding assets + cash (earning `cash`'s return, e.g. a T-bill ETF, when given). The target
    seen at a close is traded at the next close; a trade happens when any weight differs from its target by ≥ `band`
    (or on `rebalance_days`, if given)."""
    px = pd.DataFrame(closes).reindex(targets.index).ffill()
    cash_growth = (cash.reindex(px.index).ffill().pct_change().fillna(0.0) + 1.0) if cash is not None else None
    tg = targets.reindex(px.index)
    names = list(px.columns)
    units = dict.fromkeys(names, 0.0)
    balance, trades = 1.0, 0  # money not in the assets
    equity = []
    prev_target = None
    for i, day in enumerate(px.index):
        prices = px.loc[day]
        if cash_growth is not None:
            balance *= float(cash_growth.iloc[i])
        value = balance + sum(units[n] * prices[n] for n in names if units[n])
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
                    balance = value - sum(units[n] * prices[n] for n in names)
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
