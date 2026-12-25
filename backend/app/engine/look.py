"""One stock or coin in plain numbers: its trends, how wild it is, its worst fall, and the same money in SPY. Pure."""
from __future__ import annotations

import math

import pandas as pd

MONTHS = (1, 3, 6, 12)
YEARS = (1, 5, 10)
MIN_DAYS = 30


def _back(c: pd.Series, months: int) -> float | None:
    """The return since the same day `months` ago, None when the history is shorter."""
    then = c.index[-1] - pd.DateOffset(months=months)
    if c.index[0] > then + pd.Timedelta(days=4):
        return None
    return float(c.iloc[-1] / c.asof(then) - 1) if not math.isnan(c.asof(then)) else float(c.iloc[-1] / c.iloc[0] - 1)


def worst_fall(c: pd.Series) -> dict:
    """The deepest fall from a top, when it began and ended, and how far the price is from its highest close now."""
    fall = c / c.cummax() - 1
    low = fall.idxmin()
    top = c[:low].idxmax()
    return {"depth": round(float(fall.min()), 4), "from": top.date().isoformat(), "to": low.date().isoformat(), "now": round(float(fall.iloc[-1]), 4)}


def _day(c: pd.Series) -> dict:
    """How much one day moves it: what four days in five stay within, and the worst one, over the last year."""
    r = c[c.index > c.index[-1] - pd.DateOffset(years=1)].pct_change().dropna()
    return {"usual": float(r.abs().quantile(0.8)), "worst": float(r.min()), "std": float(r.std())}


def _together(c: pd.Series, spy: pd.Series) -> pd.DataFrame:
    """Both on the days both have a price (coins also trade at the weekend)."""
    return pd.concat({"own": c, "spy": spy}, axis=1, join="inner").dropna()


def _corr(both: pd.DataFrame) -> float | None:
    """How alike their weeks are, over two years. Weeks, because exchanges close at different hours."""
    weeks = both.iloc[-505:].resample("W-FRI").last().pct_change().dropna()
    return round(float(weeks["own"].corr(weeks["spy"])), 2) if len(weeks) >= 26 else None


def facts(bars: pd.DataFrame, spy: pd.DataFrame | None = None, dollars: pd.Series | None = None) -> dict:
    """`dollars`: its closes in dollars, for the comparison of money; a stock of another currency has them when the rate is known."""
    c = bars["close"].astype(float).dropna()
    if len(c) < MIN_DAYS:
        raise ValueError(f"only {len(c)} days of prices: too few to say anything")
    year = c[c.index > c.index[-1] - pd.DateOffset(years=1)]
    returns = {str(m): _back(c, m) for m in MONTHS}
    average = float(c.iloc[-200:].mean()) if len(c) >= 200 else None
    day = _day(c)
    out = {"price": float(c.iloc[-1]), "on": c.index[-1].date().isoformat(), "change": float(c.iloc[-1] / c.iloc[-2] - 1),
           "since": c.index[0].date().isoformat(), "days": len(c),
           "returns": {k: None if v is None else round(v, 4) for k, v in returns.items()},
           "average_200": average, "high_52w": float(year.max()), "low_52w": float(year.min()),
           "day": {"usual": round(day["usual"], 4), "worst": round(day["worst"], 4)}, "worst_fall": worst_fall(c), "spy": None}
    if spy is None or spy.empty:
        return out
    both = _together(c, spy["close"].astype(float))
    if len(both) < MIN_DAYS:
        return out
    last = both[both.index > both.index[-1] - pd.DateOffset(years=1)].pct_change().dropna()
    grown, money = {}, both if dollars is None else _together(dollars, spy["close"].astype(float))
    for y in YEARS if len(money) else ():
        own, other = _back(money["own"], 12 * y), _back(money["spy"], 12 * y)
        if own is not None and other is not None:
            grown[str(y)] = {"own": round(1000 * (1 + own)), "spy": round(1000 * (1 + other))}
    wild = float(last["own"].std() / last["spy"].std()) if last["spy"].std() > 0 else None
    out["spy"] = {"wild": None if wild is None else round(wild, 2), "together": _corr(both), "grown": grown,
                  "worst_fall": worst_fall(both["spy"])["depth"]}
    return out
