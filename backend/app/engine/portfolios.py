"""Portfolio strategies (design: docs/superpowers/specs/2026-12-10-strategies-design.md). Pure functions on close
series; the app and the lab use the same code.

- Momentum portfolio: at each rebalance day, hold the N symbols with the best return over `lookback` days, skipping
  the last `skip` days (Jegadeesh & Titman: 12 months minus the last one; crypto: about 4 weeks), equal weight;
  cash while the market benchmark is below its 200-day average (a guard against momentum crashes).
- Multi-asset trend: at each month end, every asset with enough history gets an equal share; it is held only while
  its close is above its `sma_days` average (≈ the 10-month average of Faber 2007), otherwise that share is cash.
- Volatility brake (Barroso & Santa-Clara 2015; design 2026-12-11): the momentum picks are scaled so the basket's
  recent volatility doesn't exceed a target; the rest is cash, never above 100%.
- Fast crypto trend (Liu & Tsyvinski 2021): BTC and ETH, each held while its return over the last `lookback` days is
  positive, checked weekly, equal shares.
A decision made at a close is traded at the next close.
"""
from __future__ import annotations

import math

import pandas as pd


def rebalance_days(index: pd.DatetimeIndex, every: str) -> list[pd.Timestamp]:
    """The last day present in `index` of each calendar month ("monthly") or ISO week ("weekly")."""
    idx = pd.DatetimeIndex(index).sort_values()
    if not len(idx):
        return []
    key = idx.to_period("M") if every == "monthly" else idx.to_period("W-SUN")
    s = pd.Series(idx, index=idx)
    return list(s.groupby(key).max())


def _upto(c: pd.Series, day: pd.Timestamp) -> pd.Series:
    return c.loc[:day].dropna()


def momentum_picks(closes: dict[str, pd.Series], day: pd.Timestamp, lookback: int, skip: int, holdings: int,
                   min_price: float = 0.0) -> list[tuple[str, float]]:
    """The `holdings` best (symbol, return) at `day`: close `skip` days ago over close `lookback` days ago."""
    scores = []
    for sym, c in closes.items():
        h = _upto(c, day)
        if len(h) <= lookback or h.index[-1] != day or h.iloc[-1] < min_price:
            continue
        past, recent = h.iloc[-1 - lookback], h.iloc[-1 - skip]
        if past > 0:
            scores.append((sym, float(recent / past - 1)))
    scores.sort(key=lambda x: -x[1])
    return scores[:holdings]


def market_ok(bench: pd.Series | None, day: pd.Timestamp, sma_days: int = 200) -> bool | None:
    """Benchmark close above its average at `day` (None: not enough history — the filter then lets trades through)."""
    if bench is None:
        return None
    h = _upto(bench, day)
    if len(h) < sma_days:
        return None
    return bool(h.iloc[-1] > h.iloc[-sma_days:].mean())


def vol_scale(closes: dict[str, pd.Series], picks: list[str], day: pd.Timestamp, lookback: int, per_year: int,
              target: float) -> float:
    """min(1, target ÷ annualised volatility of the equal-weight basket of `picks` over the last `lookback` rows up to
    `day`). 1.0 when the brake is off (target 0), nothing is held, or there is too little history."""
    if not target or not picks:
        return 1.0
    rets = pd.DataFrame({s: _upto(closes[s], day).pct_change() for s in picks}).iloc[-lookback:]
    if len(rets) < lookback or rets.isna().all(axis=None):
        return 1.0
    basket = rets.mean(axis=1, skipna=True).dropna()
    vol = float(basket.std() * math.sqrt(per_year)) if len(basket) > 1 else 0.0
    return 1.0 if vol <= 0 else min(1.0, target / vol)


def momentum_schedule(closes: dict[str, pd.Series], bench: pd.Series | None, days: list[pd.Timestamp],
                      lookback: int, skip: int, holdings: int, market_filter: bool = True,
                      min_price: float = 0.0, vol_target: float = 0.0, vol_lookback: int = 126,
                      per_year: int = 252, buffer: int = 0) -> dict[pd.Timestamp, dict[str, float]]:
    """`buffer` (G13): a current holding is kept while it still ranks within the top `holdings + buffer`."""
    out = {}
    held: list[str] = []
    for d in days:
        if market_filter and market_ok(bench, d) is False:
            out[d] = {}
            held = []
            continue
        picks = momentum_picks(closes, d, lookback, skip, holdings + buffer, min_price)
        if buffer > 0:
            keep = [x for x in picks if x[0] in held][:holdings]
            picks = keep + [x for x in picks if x[0] not in held][:holdings - len(keep)]
        else:
            picks = picks[:holdings]
        held = [x[0] for x in picks]
        k = vol_scale(closes, [s for s, _ in picks], d, vol_lookback, per_year, vol_target)
        out[d] = {s: k / holdings for s, _ in picks}
    return out


def crypto_trend_schedule(closes: dict[str, pd.Series], days: list[pd.Timestamp], lookback: int = 28
                          ) -> dict[pd.Timestamp, dict[str, float]]:
    """Equal shares of the assets; each held only while its `lookback`-day return is positive."""
    n = len(closes)
    out = {}
    for d in days:
        held = {}
        for s, c in closes.items():
            h = _upto(c, d)
            if len(h) > lookback and h.index[-1] == d and h.iloc[-1 - lookback] > 0 and h.iloc[-1] > h.iloc[-1 - lookback]:
                held[s] = 1.0 / n
        out[d] = held
    return out


def trend_schedule(closes: dict[str, pd.Series], days: list[pd.Timestamp], sma_days: int = 200
                   ) -> dict[pd.Timestamp, dict[str, float]]:
    out = {}
    for d in days:
        ready = {s: _upto(c, d) for s, c in closes.items()}
        ready = {s: h for s, h in ready.items() if len(h) >= sma_days}
        n = len(ready)
        out[d] = {s: 1.0 / n for s, h in ready.items() if h.iloc[-1] > h.iloc[-sma_days:].mean()} if n else {}
    return out


def equal_weight_schedule(closes: dict[str, pd.Series], days: list[pd.Timestamp], min_history: int
                          ) -> dict[pd.Timestamp, dict[str, float]]:
    """Every symbol with `min_history` days of data, equal weight: the fair benchmark for a picker on this universe."""
    out = {}
    for d in days:
        ready = [s for s, c in closes.items() if len(_upto(c, d)) >= min_history and _upto(c, d).index[-1] == d]
        out[d] = {s: 1.0 / len(ready) for s in ready} if ready else {}
    return out


def run_schedule(closes: dict[str, pd.Series], schedule: dict[pd.Timestamp, dict[str, float]], cost: float,
                 band: float = 0.0) -> tuple[pd.Series, float]:
    """Equity (start 1.0) following the schedule: a decision at a day's close is traded at the next day's close, with
    `cost` per unit of traded value. Returns the equity and the total turnover (in units of equity).
    `band` (G13): a holding that stays is left alone while its weight is within ±band × its target."""
    px = pd.DataFrame(closes).sort_index().ffill()
    units: dict[str, float] = {}
    cash, turnover, pending = 1.0, 0.0, None
    equity = []
    for day in px.index:
        prices = px.loc[day]
        value = cash + sum(q * prices[s] for s, q in units.items())
        if pending is not None and value > 0:
            target = {s: w for s, w in pending.items() if not math.isnan(prices.get(s, math.nan))}
            now = {s: q * prices[s] / value for s, q in units.items()}
            if band > 0:
                target = {s: (now[s] if s in now and abs(now[s] - w) <= band * w else w) for s, w in target.items()}
            traded = sum(abs(target.get(s, 0.0) - now.get(s, 0.0)) for s in set(target) | set(now)) * value
            value -= traded * cost
            turnover += traded / (value + traded * cost)
            units = {s: w * value / prices[s] for s, w in target.items()}
            cash = value - sum(q * prices[s] for s, q in units.items())
            pending = None
        equity.append(value)
        if day in schedule:
            pending = schedule[day]
    return pd.Series(equity, index=px.index), turnover


def perf(equity: pd.Series) -> dict:
    eq = equity.dropna()
    if len(eq) < 2 or eq.iloc[0] <= 0:
        return {"cagr": None, "sharpe": None, "max_drawdown": None, "days": len(eq)}
    years = (eq.index[-1] - eq.index[0]).days / 365.25
    per_year = len(eq) / years if years > 0 else 252
    ret = eq.pct_change().dropna()
    sd = ret.std()
    return {"cagr": (eq.iloc[-1] / eq.iloc[0]) ** (1 / years) - 1 if years > 0 else None,
            "sharpe": float(ret.mean() / sd * math.sqrt(per_year)) if sd > 0 else None,
            "max_drawdown": float((eq / eq.cummax() - 1).min()), "days": len(eq)}


def split_stats(equity: pd.Series, cut: pd.Timestamp) -> dict[str, dict]:
    return {"all": perf(equity), "older": perf(equity[equity.index < cut]), "recent": perf(equity[equity.index >= cut])}


def next_rebalance(last_day: pd.Timestamp, every: str) -> pd.Timestamp:
    """The calendar date the next rebalance is due on (month end / week end after `last_day`)."""
    period = last_day.to_period("M" if every == "monthly" else "W-SUN") + 1  # the period after the last rebalance
    return period.end_time.normalize()


# ---- today, for the app ---------------------------------------------------------------------------------------
def momentum_now(closes: dict[str, pd.Series], bench: pd.Series, p: dict, capital: float) -> dict:
    """What the momentum portfolio holds since its last rebalance, and what it would pick at today's close."""
    budget = round(capital * float(p["capital_pct"]) / 100, 2)
    idx = bench.dropna().index
    days = rebalance_days(idx, p["rebalance"])
    if not days:
        return {"available": False, "budget": budget}
    # the newest day is the end of its month / week only once that period is over: until then the last completed one
    last = days[-2] if days[-1] == idx[-1] and len(days) > 1 else days[-1]
    ok = market_ok(bench, last) if p["market_filter"] else None
    picks = [] if ok is False else momentum_picks(closes, last, p["lookback_days"], p["skip_days"], p["holdings"],
                                                  p.get("min_price", 0))
    per_year = int(p.get("per_year", 252))
    target = float(p.get("vol_target_pct", 0) or 0) / 100
    exposure = vol_scale(closes, [s for s, _ in picks], last, int(p.get("vol_lookback_days", 126)), per_year, target)
    basket_vol = _basket_vol(closes, [s for s, _ in picks], last, int(p.get("vol_lookback_days", 126)), per_year)
    today_ok = market_ok(bench, idx[-1]) if p["market_filter"] else None
    preview = [] if today_ok is False else momentum_picks(closes, idx[-1], p["lookback_days"], p["skip_days"],
                                                          p["holdings"], p.get("min_price", 0))
    amount = budget * exposure / int(p["holdings"])

    def row(sym, score):
        c = closes[sym].dropna()
        px = float(c.iloc[-1])
        return {"symbol": sym, "score": score, "weight": exposure / int(p["holdings"]), "amount": round(amount, 2),
                "close": px, "qty": amount / px if px else 0.0}
    held = {s for s, _ in picks}
    return {"available": True, "budget": budget, "as_of": idx[-1].date().isoformat(),
            "rebalanced_on": last.date().isoformat(), "next_rebalance": next_rebalance(last, p["rebalance"]).date().isoformat(),
            "market_ok": ok, "market_ok_today": today_ok, "cash": ok is False,
            "exposure": round(exposure, 4), "vol_target": target or None,
            "basket_vol": None if basket_vol is None else round(basket_vol, 4),
            "holdings": [row(s, sc) for s, sc in picks],
            "preview": [{"symbol": s, "score": sc, "new": s not in held} for s, sc in preview]}


def _basket_vol(closes, picks, day, lookback, per_year) -> float | None:
    if not picks:
        return None
    rets = pd.DataFrame({s: _upto(closes[s], day).pct_change() for s in picks}).iloc[-lookback:]
    basket = rets.mean(axis=1, skipna=True).dropna()
    return float(basket.std() * math.sqrt(per_year)) if len(basket) > 1 else None


def crypto_trend_now(closes: dict[str, pd.Series], p: dict, capital: float) -> dict:
    """Each coin's state at the last completed week (what is held) and its return now (what the next check sees)."""
    budget = round(capital * float(p["capital_pct"]) / 100, 2)
    lb = int(p["lookback_days"])
    ready = {s: c.dropna() for s, c in closes.items() if len(c.dropna()) > lb}
    if not ready:
        return {"available": False, "budget": budget, "assets": []}
    union = pd.DatetimeIndex(sorted(set().union(*[c.index for c in ready.values()])))
    days = rebalance_days(union, "weekly")
    last = days[-2] if days[-1] == union[-1] and len(days) > 1 else days[-1]  # the last COMPLETED week
    held = crypto_trend_schedule(ready, [last], lb)[last]
    assets = []
    for s, c in ready.items():
        w = held.get(s, 0.0)
        px = float(c.iloc[-1])
        h = c.loc[:last]
        assets.append({"symbol": s, "close": px, "held": s in held, "weight": w, "amount": round(w * budget, 2),
                       "qty": w * budget / px if px else 0.0,
                       "return_then": float(h.iloc[-1] / h.iloc[-1 - lb] - 1) if len(h) > lb else None,
                       "return_now": float(c.iloc[-1] / c.iloc[-1 - lb] - 1), "as_of": c.index[-1].date().isoformat()})
    return {"available": True, "budget": budget, "rebalanced_on": last.date().isoformat(),
            "next_rebalance": next_rebalance(last, "weekly").date().isoformat(), "assets": assets,
            "invested": round(sum(a["amount"] for a in assets), 2)}


def trend_now(closes: dict[str, pd.Series], p: dict, capital: float) -> dict:
    """Each asset's state at the last month end (what is held) and today (what the next check would see)."""
    budget = round(capital * float(p["capital_pct"]) / 100, 2)
    sma_days = int(p["sma_days"])
    ready = {s: c.dropna() for s, c in closes.items() if len(c.dropna()) >= sma_days}
    if not ready:
        return {"available": False, "budget": budget, "assets": []}
    union = pd.DatetimeIndex(sorted(set().union(*[c.index for c in ready.values()])))
    days = rebalance_days(union, "monthly")
    last = days[-2] if days[-1] == union[-1] and len(days) > 1 else days[-1]  # the last COMPLETED month end
    held = trend_schedule(ready, [last], sma_days)[last]
    assets = []
    for s, c in ready.items():
        sma_now = float(c.iloc[-sma_days:].mean())
        w = held.get(s, 0.0)
        px = float(c.iloc[-1])
        assets.append({"symbol": s, "close": px, "sma": sma_now, "above_now": bool(px > sma_now),
                       "held": s in held, "weight": w, "amount": round(w * budget, 2),
                       "qty": w * budget / px if px else 0.0, "as_of": c.index[-1].date().isoformat()})
    return {"available": True, "budget": budget, "rebalanced_on": last.date().isoformat(),
            "next_rebalance": next_rebalance(last, "monthly").date().isoformat(), "assets": assets,
            "invested": round(sum(a["amount"] for a in assets), 2)}
