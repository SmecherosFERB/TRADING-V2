"""Live (forward) tracking of the portfolio strategies.

After each daily run the decision of the last COMPLETED rebalance period is saved once, dated the day the app made it
(`decided_on`) and never rewritten — later settings or data changes don't touch past decisions. Results are marked to
market with the same simulator as the backtests: a decision is bought at the next close after `decided_on`, so no
price the app couldn't have known goes in. This is the honest record of what the strategy would have done since it
went live (design: docs/superpowers/specs/2026-12-10-strategies-design.md)."""
from __future__ import annotations

import logging
from datetime import date

import pandas as pd

from app import db
from app.config import get_param
from app.engine import portfolios as pf
from app.engine.setups.base import clean
from app.store import BarStore

log = logging.getLogger(__name__)

BENCH = {"stocks": "SPY", "crypto": "BTC"}
KEYS = ("momentum_portfolio:stocks", "momentum_portfolio:crypto", "trend_portfolio", "crypto_trend")
PER_YEAR = {"stocks": 252, "crypto": 365}
EQUAL_WEIGHT_BENCH = ("trend_portfolio", "crypto_trend")
TOO_EARLY_DAYS = 90  # under three months of live results: too early to judge


def load_closes(store: BarStore, market: str, syms=None, min_len: int = 1) -> dict[str, pd.Series]:
    d = store.root / market
    names = list(syms) if syms is not None else ([p.stem for p in d.glob("*.parquet")] if d.exists() else [])
    out = {}
    for sym in names:
        b = store.load(market, sym)
        if b is not None and len(b) >= min_len:
            out[sym] = clean(b)["close"]
    return out


def trend_symbols(tp: dict) -> dict[str, list[str]]:
    return {m: [s for s, on in tp[f"assets_{m}"].items() if on] for m in ("stocks", "crypto")}


def momentum_inputs(store: BarStore, market: str) -> tuple[dict[str, pd.Series], pd.Series | None]:
    """The momentum universe of a market (stocks: without the benchmarks and the trend ETFs) and its benchmark."""
    p = get_param("strategies.momentum_portfolio")[market]
    bench = load_closes(store, market, [BENCH[market]]).get(BENCH[market])
    tp = get_param("strategies.trend_portfolio")
    skip = (set(trend_symbols(tp)["stocks"]) | set(get_param("universe.benchmarks.stocks")) | {"BIL"}) if market == "stocks" else set()
    universe = {k: v for k, v in load_closes(store, market, min_len=p["lookback_days"] + 1).items() if k not in skip}
    return universe, bench


def trend_inputs(store: BarStore) -> dict[str, pd.Series]:
    syms = trend_symbols(get_param("strategies.trend_portfolio"))
    return {**load_closes(store, "stocks", syms["stocks"]), **load_closes(store, "crypto", syms["crypto"])}


def crypto_trend_inputs(store: BarStore) -> dict[str, pd.Series]:
    ct = get_param("strategies.crypto_trend")
    return load_closes(store, "crypto", [s for s, on in ct["assets"].items() if on])


def _last_completed(days: list[pd.Timestamp], last_index: pd.Timestamp) -> pd.Timestamp | None:
    if not days:
        return None
    return days[-2] if days[-1] == last_index and len(days) > 1 else days[-1]


def decision(store: BarStore, key: str) -> tuple[str, dict[str, float], dict] | None:
    """(period end, target weights, settings used) of the last completed rebalance period, or None (no data / off)."""
    if key == "trend_portfolio":
        tp = get_param("strategies.trend_portfolio")
        closes = {s: c.dropna() for s, c in trend_inputs(store).items()}
        ready = {s: c for s, c in closes.items() if len(c) >= tp["sma_days"]}
        if not tp["enabled"] or not ready:
            return None
        union = pd.DatetimeIndex(sorted(set().union(*[c.index for c in ready.values()])))
        last = _last_completed(pf.rebalance_days(union, "monthly"), union[-1])
        w = pf.trend_schedule(ready, [last], tp["sma_days"])[last]
        return last.date().isoformat(), w, {"capital_pct": tp["capital_pct"], "sma_days": tp["sma_days"], "assets": sorted(ready)}
    if key == "crypto_trend":
        ct = get_param("strategies.crypto_trend")
        lb = int(ct["lookback_days"])
        ready = {s: c.dropna() for s, c in crypto_trend_inputs(store).items() if len(c.dropna()) > lb}
        if not ct["enabled"] or not ready:
            return None
        union = pd.DatetimeIndex(sorted(set().union(*[c.index for c in ready.values()])))
        last = _last_completed(pf.rebalance_days(union, "weekly"), union[-1])
        w = pf.crypto_trend_schedule(ready, [last], lb)[last]
        return last.date().isoformat(), w, {"capital_pct": ct["capital_pct"], "lookback_days": lb, "assets": sorted(ready)}
    market = key.split(":")[1]
    mp = get_param("strategies.momentum_portfolio")
    p = mp[market]
    if not mp["enabled"] or not mp["markets"].get(market, True):
        return None
    universe, bench = momentum_inputs(store, market)
    if bench is None or bench.dropna().empty:
        return None
    idx = bench.dropna().index
    last = _last_completed(pf.rebalance_days(idx, p["rebalance"]), idx[-1])
    w = pf.momentum_schedule(universe, bench, [last], p["lookback_days"], p["skip_days"], p["holdings"],
                             p["market_filter"], p.get("min_price", 0), vol_target=float(p.get("vol_target_pct", 0) or 0) / 100,
                             vol_lookback=int(p.get("vol_lookback_days", 126)), per_year=PER_YEAR[market])[last]
    return last.date().isoformat(), w, dict(p)


def record_decisions(conn, store: BarStore, market: str, session: date) -> list[dict]:
    """After a run: save the decisions of the last completed periods that aren't saved yet. Returns the added ones."""
    keys = ["momentum_portfolio:stocks", "trend_portfolio"] if market == "stocks" else ["momentum_portfolio:crypto", "crypto_trend"]
    added = []
    for key in keys:
        d = decision(store, key)
        if d is None:
            continue
        period_end, weights, settings = d
        if db.add_portfolio_decision(conn, key, period_end, session.isoformat(), weights, settings):
            added.append({"key": key, "period_end": period_end, "weights": weights})
            log.info("portfolio decision %s for %s: %s", key, period_end, ", ".join(weights) or "cash")
    return added


def _downsample(eq: pd.Series, n: int = 120) -> list[dict]:
    step = max(1, len(eq) // n)
    pts = eq.iloc[::step]
    if len(eq) and pts.index[-1] != eq.index[-1]:
        pts = pd.concat([pts, eq.iloc[[-1]]])
    return [{"date": d.date().isoformat(), "value": round(float(v), 5)} for d, v in pts.items()]


def track(conn, store: BarStore) -> dict[str, dict]:
    """Live results per portfolio since its first saved decision, next to its benchmark."""
    out = {}
    for key in KEYS:
        rows = db.portfolio_decisions(conn, key)
        market = "stocks" if key == "trend_portfolio" else "crypto" if key == "crypto_trend" else key.split(":")[1]
        bench_name = "equal-weight buy & hold" if key in EQUAL_WEIGHT_BENCH else BENCH[market]
        empty = {"started_on": None, "decisions": 0, "points": [], "benchmark_points": [], "total_return": None,
                 "benchmark_return": None, "max_drawdown": None, "days": 0, "verdict": "not_started",
                 "benchmark": bench_name, "holdings": {}}
        if not rows:
            out[key] = empty
            continue
        schedule = {pd.Timestamp(r["decided_on"]): r["weights"] for r in rows}
        syms = set().union(*[set(r["weights"]) for r in rows])
        if key in EQUAL_WEIGHT_BENCH:
            all_assets = trend_inputs(store) if key == "trend_portfolio" else crypto_trend_inputs(store)
            closes = {s: c for s, c in all_assets.items() if s in syms or s in rows[0]["settings"].get("assets", [])}
            cost = float(get_param("costs.stocks" if key == "trend_portfolio" else "costs.crypto"))
        else:
            closes = load_closes(store, market, sorted(syms | {BENCH[market]}))
            cost = float(get_param(f"costs.{market}"))
        start = pd.Timestamp(rows[0]["decided_on"])
        held = {s: c for s, c in closes.items() if s in syms}
        if not held:  # every decision so far was cash
            held = {BENCH[market]: closes[BENCH[market]]} if BENCH[market] in closes else {}
        eq, _ = pf.run_schedule(held, schedule, cost) if held else (pd.Series(dtype=float), 0.0)
        eq = eq[eq.index >= start]
        if key in EQUAL_WEIGHT_BENCH:
            assets = {s: c for s, c in closes.items() if s in rows[0]["settings"].get("assets", [])}
            first = [s for s, c in assets.items() if not c.loc[:start].dropna().empty]
            beq, _ = pf.run_schedule(assets, {start: {s: 1 / len(first) for s in first}}, cost) if first else (pd.Series(dtype=float), 0)
        else:
            b = closes.get(BENCH[market])
            beq = (b / b.loc[:start].dropna().iloc[-1]) if b is not None and not b.loc[:start].dropna().empty else pd.Series(dtype=float)
        beq = beq[beq.index >= start] if len(beq) else beq
        days = (eq.index[-1] - start).days if len(eq) else 0
        ret = float(eq.iloc[-1] / eq.iloc[0] - 1) if len(eq) else None
        bret = float(beq.iloc[-1] / beq.iloc[0] - 1) if len(beq) else None
        verdict = "too_early" if days < TOO_EARLY_DAYS else ("ahead" if ret is not None and bret is not None and ret > bret else "behind")
        out[key] = {**empty, "started_on": start.date().isoformat(), "decisions": len(rows),
                    "points": _downsample(eq / eq.iloc[0]) if len(eq) else [],
                    "benchmark_points": _downsample(beq / beq.iloc[0]) if len(beq) else [],
                    "total_return": ret, "benchmark_return": bret,
                    "max_drawdown": float((eq / eq.cummax() - 1).min()) if len(eq) else None,
                    "days": days, "verdict": verdict, "holdings": rows[-1]["weights"],
                    "last_decision": {"period_end": rows[-1]["period_end"], "decided_on": rows[-1]["decided_on"]}}
    return out
