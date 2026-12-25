"""The Core book today: what it holds since the last completed week, and what it would hold at the newest close."""
from __future__ import annotations

import pandas as pd

from app.engine.corebook.book import (
    BILLS,
    MIN_DAYS,
    SIMPLE_BAND,
    align,
    simple_mix,
    targets,
    with_market,
)
from app.engine.corebook.indicators import trend_score
from app.engine.corebook.simulate import BAND
from app.engine.corebook.sleeves import COINS, LOOKBACKS, week_ends


def _sessions(first: pd.Timestamp, last: pd.Timestamp) -> pd.DatetimeIndex:
    """New York trading days from `first` to `last`, both included."""
    from app.store import _nyse

    return _nyse().schedule(start_date=first.date(), end_date=last.date()).index if first <= last else pd.DatetimeIndex([])


def _sunday(day: pd.Timestamp) -> pd.Timestamp:
    return day.to_period("W-SUN").end_time.normalize()


def week_is_over(day: pd.Timestamp) -> bool:
    """No New York trading day is left in `day`'s week: after Friday's close the week counts at once."""
    return _sessions(day + pd.Timedelta(days=1), _sunday(day)).empty


def upcoming_session(day: pd.Timestamp) -> pd.Timestamp:
    """The first New York trading day after `day`."""
    return _sessions(day + pd.Timedelta(days=1), day + pd.Timedelta(days=10))[0]


def next_check(decided: pd.Timestamp) -> pd.Timestamp:
    """The last trading day of the week after `decided`: a Friday, or earlier in a holiday week."""
    monday = _sunday(decided) + pd.Timedelta(days=1)
    return _sessions(monday, _sunday(monday))[-1]


def decision_day(index: pd.DatetimeIndex) -> pd.Timestamp:
    """The last day of the last completed week."""
    ends = week_ends(index)
    return ends[-1] if len(ends) < 2 or week_is_over(ends[-1]) else ends[-2]


def kept_as(cb: dict) -> dict:
    """What the owner's settings change about the weights: the band, the part always in SPY, or a plain 60/40 instead of the rules."""
    if cb["rules"] == "simple":
        return {"band": SIMPLE_BAND, "market_pct": 0.0, "simple": True}
    return {"band": cb["band_pct"] / 100, "market_pct": cb["market_pct"], "simple": False}


def _recent(closes: dict[str, pd.Series], market_pct: float, simple: bool) -> tuple[pd.DataFrame, pd.DataFrame]:
    """(closes, targets) of the last days: enough for the longest look-back plus the days since the last check."""
    px = align(closes).iloc[-(MIN_DAYS + 100):]
    return px, simple_mix(px) if simple else with_market(targets(px), market_pct / 100)


def weights_now(closes: dict[str, pd.Series], market_pct: float = 0.0, simple: bool = False) -> tuple[pd.Timestamp, dict[str, float]] | None:
    """(decision day, weights with T-bills, summing to 1), or None without a year of SPY prices."""
    if "SPY" not in closes or len(closes["SPY"].dropna()) < MIN_DAYS:
        return None
    return _held(*_recent(closes, market_pct, simple))


def _held(px: pd.DataFrame, want: pd.DataFrame) -> tuple[pd.Timestamp, dict[str, float]]:
    day = decision_day(px.index)
    w = {s: float(x) for s, x in want.loc[day].items() if x > 0}
    return day, {**w, BILLS: max(0.0, 1 - sum(w.values()))}


def core_now(closes: dict[str, pd.Series], capital_pct: float, capital: float, band: float = BAND, market_pct: float = 0.0,
             simple: bool = False) -> dict:
    budget = round(capital * capital_pct / 100, 2)
    if "SPY" not in closes or len(closes["SPY"].dropna()) < MIN_DAYS:
        return {"available": False, "budget": budget, "assets": []}
    px, want = _recent(closes, market_pct, simple)
    day, held = _held(px, want)
    today = want.iloc[-1]
    scores = trend_score(px, LOOKBACKS).iloc[-1]
    assets = []
    for s in px.columns:
        c = closes[s].dropna()
        price, w = float(c.iloc[-1]), held.get(s, 0.0)
        next_w = 1 - float(today.sum()) if s == BILLS else float(today.get(s, 0.0))
        score = None if s == BILLS or pd.isna(scores[s]) else float(scores[s])
        assets.append({"symbol": s, "market": "crypto" if s in COINS else "stocks", "close": price, "held": w > 0,
                       "weight": w, "weight_next": max(0.0, next_w), "trend": score, "amount": round(w * budget, 2),
                       "qty": w * budget / price if price else 0.0, "as_of": c.index[-1].date().isoformat()})
    assets.sort(key=lambda a: (a["symbol"] == BILLS, -a["weight"], a["symbol"]))
    return {"available": True, "budget": budget, "rebalanced_on": day.date().isoformat(), "next_rebalance": next_check(day).date().isoformat(),
            "band": band, "market_pct": market_pct, "simple": simple, "assets": assets, "invested": round(sum(a["amount"] for a in assets if a["symbol"] != BILLS), 2)}
