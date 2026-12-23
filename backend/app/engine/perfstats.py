"""Performance statistics of an equity curve, and the Deflated Sharpe Ratio (design 2026-12-12, U2).

Deflated Sharpe Ratio (Bailey & López de Prado, "The Deflated Sharpe Ratio", JPM 2014): the probability that the
true Sharpe ratio is above zero after allowing for (a) non-normal returns (skew, fat tails) and (b) having picked
the best of `trials` variants. Per-period (not annualised) Sharpe ratios are used inside the formula. The variance of
the trials' Sharpe ratios is not known here, so the sampling variance of the Sharpe estimate stands in for it (a
common approximation).
"""
from __future__ import annotations

import math
from statistics import NormalDist

import numpy as np
import pandas as pd

_N = NormalDist()
EULER = 0.5772156649015329
MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


def stats(equity: pd.Series, per_year: int = 252) -> dict:
    eq = equity.dropna()
    if len(eq) < 3 or eq.iloc[0] <= 0:
        return {"cagr": None, "vol": None, "sharpe": None, "sortino": None, "max_drawdown": None,
                "worst_year": None, "best_year": None, "days": len(eq)}
    r = eq.pct_change().dropna()
    years = (eq.index[-1] - eq.index[0]).days / 365.25
    sd = float(r.std())
    downside = math.sqrt(float((np.minimum(r, 0) ** 2).mean()))
    yearly = eq.groupby(eq.index.year).last() / eq.groupby(eq.index.year).last().shift(1).fillna(eq.iloc[0]) - 1
    return {"cagr": (eq.iloc[-1] / eq.iloc[0]) ** (1 / years) - 1 if years > 0 else None,
            "vol": sd * math.sqrt(per_year),
            "sharpe": float(r.mean()) / sd * math.sqrt(per_year) if sd > 0 else None,
            "sortino": float(r.mean()) / downside * math.sqrt(per_year) if downside > 0 else None,
            "max_drawdown": float((eq / eq.cummax() - 1).min()),
            "worst_year": float(yearly.min()), "best_year": float(yearly.max()), "days": len(eq)}


def monthly_table(equity: pd.Series) -> pd.DataFrame:
    """Rows: years; columns: Jan…Dec and Year (compounded returns)."""
    eq = equity.dropna()
    month_end = eq.groupby([eq.index.year, eq.index.month]).last()
    prev = month_end.shift(1)
    prev.iloc[0] = eq.iloc[0]
    m = month_end / prev - 1
    tab = pd.DataFrame(index=sorted({y for y, _ in m.index}), columns=[*MONTHS, "Year"], dtype=float)
    for (y, mo), v in m.items():
        tab.loc[y, MONTHS[mo - 1]] = v
    for y in tab.index:
        vals = tab.loc[y, MONTHS].dropna()
        tab.loc[y, "Year"] = float(np.prod(1 + vals.to_numpy()) - 1)
    return tab


def _moments(r: pd.Series) -> tuple[float, float, float, int]:
    r = pd.Series(r).dropna()
    sd = float(r.std())
    sr = float(r.mean()) / sd if sd > 0 else 0.0
    skew = float(r.skew())
    kurt = float(r.kurt()) + 3.0  # pandas gives excess kurtosis
    return sr, skew, kurt, len(r)


def _sr_sd(sr: float, skew: float, kurt: float, n: int) -> float:
    return math.sqrt(max(1e-12, (1 - skew * sr + (kurt - 1) / 4 * sr * sr) / max(1, n - 1)))


def probabilistic_sharpe(returns: pd.Series, benchmark_sr: float = 0.0) -> float:
    """P(true per-period Sharpe > benchmark_sr) given skew and kurtosis."""
    sr, skew, kurt, n = _moments(returns)
    return _N.cdf((sr - benchmark_sr) / _sr_sd(sr, skew, kurt, n))


def deflated_sharpe(returns: pd.Series, trials: int) -> float:
    """PSR against the Sharpe ratio expected from the best of `trials` unskilled variants."""
    if trials <= 1:
        return probabilistic_sharpe(returns, 0.0)
    sr, skew, kurt, n = _moments(returns)
    sd = _sr_sd(sr, skew, kurt, n)
    sr0 = sd * ((1 - EULER) * _N.inv_cdf(1 - 1 / trials) + EULER * _N.inv_cdf(1 - 1 / (trials * math.e)))
    return _N.cdf((sr - sr0) / sd)


def profit_factor(results: list[float]) -> float | None:
    """Gross profit ÷ gross loss (None without losses). Above ~3 in a backtest is suspicious of overfitting."""
    gains = sum(r for r in results if r > 0)
    losses = -sum(r for r in results if r < 0)
    return gains / losses if losses > 0 else None


def max_drawdown_of(pnl: list[float]) -> float:
    """Worst drop of an account that compounds these per-trade results (shares of the account), in order."""
    eq = np.cumprod(1 + np.asarray(pnl, dtype=float))
    peak = np.maximum.accumulate(np.concatenate([[1.0], eq]))[1:]
    return float((eq / peak - 1).min()) if len(eq) else 0.0


def monte_carlo_drawdowns(pnl: list[float], runs: int = 2000, seed: int = 0) -> dict:
    """The same trades in random orders: how bad the worst drop could have been, not only the one history
    (design 2026-12-23, G4). Returns the median and the worst-5% drawdown over `runs` shuffles."""
    rng = np.random.default_rng(seed)
    arr = np.asarray(pnl, dtype=float)
    dds = np.array([max_drawdown_of(list(rng.permutation(arr))) for _ in range(runs)]) if len(arr) else np.zeros(1)
    return {"runs": runs, "median": round(float(np.median(dds)), 4), "worst_5pct": round(float(np.percentile(dds, 5)), 4),
            "history": round(max_drawdown_of(list(arr)), 4)}
