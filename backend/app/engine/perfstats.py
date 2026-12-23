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


def _sharpe(r: np.ndarray, per_year: int = 252) -> float:
    sd = float(np.std(r, ddof=1)) if len(r) > 1 else 0.0
    return float(np.mean(r)) / sd * math.sqrt(per_year) if sd > 0 else 0.0


def rolling_vs(equity: pd.Series, bench: pd.Series, years: int = 3) -> dict:
    """Every `years`-long window starting each month (G11): the share in which the account's Sharpe is strictly above
    the benchmark's, and the share in which its total return is."""
    df = pd.concat([equity, bench], axis=1, keys=["a", "b"]).dropna()
    starts = df.groupby(df.index.to_period("M")).head(1).index
    sh = ret = n = 0
    for s in starts:
        end = s + pd.DateOffset(years=years)
        if end > df.index[-1]:
            break
        w = df[(df.index >= s) & (df.index <= end)]
        ra, rb = w["a"].pct_change().dropna().to_numpy(), w["b"].pct_change().dropna().to_numpy()
        n += 1
        sh += _sharpe(ra) > _sharpe(rb) + 1e-12
        ret += w["a"].iloc[-1] / w["a"].iloc[0] > w["b"].iloc[-1] / w["b"].iloc[0]
    return {"windows": n, "sharpe_share": sh / n if n else None, "return_share": ret / n if n else None, "years": years}


def bootstrap_sharpe_diff(ra: pd.Series, rb: pd.Series, runs: int = 2000, block: int = 21, seed: int = 7) -> dict:
    """Moving-block bootstrap of daily returns, both series resampled with the same blocks (G11): the 5th, 50th and
    95th percentiles of (Sharpe a − Sharpe b) and the share of runs above zero."""
    df = pd.concat([ra, rb], axis=1).dropna().to_numpy(dtype=float)
    n = len(df)
    rng = np.random.default_rng(seed)
    k = math.ceil(n / block)
    diffs = np.empty(runs)
    for i in range(runs):
        starts = rng.integers(0, n - block + 1, size=k)
        idx = (starts[:, None] + np.arange(block)).ravel()[:n]
        s = df[idx]
        diffs[i] = _sharpe(s[:, 0]) - _sharpe(s[:, 1])
    return {"runs": runs, "block": block, "p5": float(np.percentile(diffs, 5)), "median": float(np.median(diffs)),
            "p95": float(np.percentile(diffs, 95)), "share_above_zero": float(np.mean(diffs > 0))}
