"""Live (forward) tracking of the portfolio strategies.

After each daily run the decision of the last COMPLETED rebalance period is saved once, dated the day the app made it
(`decided_on`) and never rewritten — later settings or data changes don't touch past decisions. Results are marked to
market with the same simulator as the backtests: a decision is bought at the next close after `decided_on`, so no
price the app couldn't have known goes in. This is the honest record of what the strategy would have done since it
went live (design: docs/superpowers/specs/2026-12-10-strategies-design.md)."""
from __future__ import annotations

import logging
from datetime import UTC, date, datetime, time, timedelta

import pandas as pd

from app import db
from app.config import get_param
from app.engine import portfolios as pf
from app.engine.corebook import book
from app.engine.corebook.live import kept_as, upcoming_session, week_is_over, weights_now
from app.engine.corebook.sleeves import COINS
from app.engine.costs import cost_of
from app.engine.setups.base import clean
from app.store import BarStore, last_completed_session

log = logging.getLogger(__name__)

BENCH = {"stocks": "SPY", "crypto": "BTC"}
KEYS = ("momentum_portfolio:stocks", "momentum_portfolio:crypto", "core_book", "crypto_trend")
PER_YEAR = {"stocks": 252, "crypto": 365}
WILD = {"stocks": 0.30, "crypto": 0.60}   # further from the 5 closes before it than any real one since 2005 (funds) and 2017 (coins)
FIRST_WEEK = 7       # days: portfolios that start this soon after each other were installed together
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


def core_symbols() -> dict[str, list[str]]:
    return {"stocks": [s for s in book.SYMBOLS if s not in COINS], "crypto": list(COINS)}


def band() -> float:
    """How far a holding may drift from its target before it is traded, as a share of the target (G13)."""
    return float(get_param("account.rebalance_band_pct") or 0) / 100


def momentum_inputs(store: BarStore, market: str) -> tuple[dict[str, pd.Series], pd.Series | None]:
    """The momentum universe of a market (stocks: without the benchmarks and the Core book's ETFs) and its benchmark."""
    p = get_param("strategies.momentum_portfolio")[market]
    bench = load_closes(store, market, [BENCH[market]]).get(BENCH[market])
    skip = (set(core_symbols()["stocks"]) | set(get_param("universe.benchmarks.stocks"))) if market == "stocks" else set()
    universe = {k: v for k, v in load_closes(store, market, min_len=p["lookback_days"] + 1).items() if k not in skip}
    return universe, bench


def core_inputs(store: BarStore) -> dict[str, pd.Series]:
    syms = core_symbols()
    return {**load_closes(store, "stocks", syms["stocks"]), **load_closes(store, "crypto", syms["crypto"])}


def crypto_trend_inputs(store: BarStore) -> dict[str, pd.Series]:
    ct = get_param("strategies.crypto_trend")
    return load_closes(store, "crypto", [s for s, on in ct["assets"].items() if on])


def _chosen_from(key: str) -> list[tuple[str, str]]:
    if key == "core_book":
        if get_param("strategies.core_book.rules") == "simple":
            return [("stocks", s) for s in (*book.SIMPLE, book.BILLS)]
        return [(m, s) for m, syms in core_symbols().items() for s in syms]
    if key == "crypto_trend":
        return [("crypto", s) for s, on in get_param("strategies.crypto_trend")["assets"].items() if on]
    return []


def missing_prices(store: BarStore, key: str) -> list[str]:
    """Symbols a portfolio chooses from that have no price history yet (first download, or right after an update that
    added some). Decided without them, its weights would be wrong."""
    return [s for m, s in _chosen_from(key) if not store.path(m, s).exists()]


def wild(closes: pd.Series, market: str) -> pd.Series:
    """The closes of the last week that can't be right: a split that was missed, a slipped decimal point."""
    c = closes.dropna().iloc[-10:]
    away = (c / c.shift(1).rolling(5, min_periods=3).median() - 1).abs().iloc[-5:]
    return c[away[away > WILD[market]].index]


def wrong_prices(store: BarStore, key: str) -> list[str]:
    out = []
    for m, s in _chosen_from(key):
        b = store.load(m, s)
        if b is not None and len(bad := wild(b["close"], m)):
            out.append(f"{s} ({bad.iloc[-1]:g} on {bad.index[-1].date()})")
    return out


def old_prices(store: BarStore, key: str, check: date) -> list[str]:
    """Symbols whose newest price is from before the weekly check, with its date: one failed download is enough to change every
    weight. On a Friday evening the Core book takes the coins' Thursday close, because their Friday isn't over yet."""
    out = []
    for m, s in _chosen_from(key):
        b = store.load(m, s)
        needed = check - timedelta(days=1) if key == "core_book" and m == "crypto" else check
        if b is not None and (last := b.index[-1].date()) < needed:
            out.append(f"{s} ({last})")
    return out


def _last_check(key: str, now: datetime) -> date:
    """The last day of the last week that is over, for which prices can already be there."""
    if key == "crypto_trend":
        day = last_completed_session("crypto", now)
        return day - timedelta(days=(day.weekday() + 1) % 7)
    day = pd.Timestamp(last_completed_session("stocks", now))
    if week_is_over(day):
        return day.date()
    return last_completed_session("stocks", datetime.combine(day.date() - timedelta(days=day.weekday()), time(0), UTC))


def checked_next(now: datetime | None = None) -> dict[str, date]:
    """Portfolio → day of its next check, when that is the very next close: trades placed now may have to be changed right after."""
    now, out = now or datetime.now(UTC), {}
    session = upcoming_session(pd.Timestamp(last_completed_session("stocks", now)))
    if is_on("core_book") and week_is_over(session):
        out["core_book"] = session.date()
    coins = last_completed_session("crypto", now) + timedelta(days=1)
    if is_on("crypto_trend") and coins.weekday() == 6:
        out["crypto_trend"] = coins
    return out


def waiting(store: BarStore, now: datetime | None = None) -> dict[str, str]:
    """Weekly portfolio → why its trades can't be listed yet. Until a run has fetched every price, up to and including the last
    weekly check, the list would be wrong or out of date."""
    now, out = now or datetime.now(UTC), {}
    for key, name in (("core_book", "Core book"), ("crypto_trend", "Fast crypto trend")):
        if not is_on(key):
            continue
        if gone := missing_prices(store, key):
            out[key] = f"{name}: no prices yet for {', '.join(gone)}"
            continue
        if old := old_prices(store, key, _last_check(key, now)):
            shown = ", ".join(old[:3]) + (f" and {len(old) - 3} more" if len(old) > 3 else "")
            out[key] = f"{name}: prices from before the last weekly check for {shown}"
        elif wrong := wrong_prices(store, key):
            out[key] = f"{name}: a price that looks wrong for {', '.join(wrong)}"
    return out


def _last_completed(days: list[pd.Timestamp], last_index: pd.Timestamp) -> pd.Timestamp | None:
    if not days:
        return None
    return days[-2] if days[-1] == last_index and len(days) > 1 else days[-1]


def decision(store: BarStore, key: str) -> tuple[str, dict[str, float], dict] | None:
    """(period end, target weights, settings used) of the last completed rebalance period, or None (no data / off)."""
    if missing_prices(store, key) or wrong_prices(store, key):
        return None
    if key == "core_book":
        cb = get_param("strategies.core_book")
        how = kept_as(cb)
        d = weights_now(core_inputs(store), how["market_pct"], how["simple"]) if cb["enabled"] else None
        return None if d is None or old_prices(store, key, d[0].date()) else (d[0].date().isoformat(), d[1], {"capital_pct": cb["capital_pct"], "market_pct": how["market_pct"], "simple": how["simple"], "assets": sorted(d[1])})
    if key == "crypto_trend":
        ct = get_param("strategies.crypto_trend")
        lb = int(ct["lookback_days"])
        ready = {s: c.dropna() for s, c in crypto_trend_inputs(store).items() if len(c.dropna()) > lb}
        if not ct["enabled"] or not ready:
            return None
        union = pd.DatetimeIndex(sorted(set().union(*[c.index for c in ready.values()])))
        last = _last_completed(pf.rebalance_days(union, "weekly"), union[-1])
        if old_prices(store, key, last.date()):
            return None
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
    days = [d for d in pf.rebalance_days(idx, p["rebalance"]) if d <= last]
    w = pf.momentum_weights(universe, bench, days, p, PER_YEAR[market])
    return last.date().isoformat(), w, dict(p)


def record_decisions(conn, store: BarStore, market: str, session: date) -> list[dict]:
    """After a run: save the decisions of the last completed periods that aren't saved yet. Returns the added ones."""
    keys = ["momentum_portfolio:stocks", "core_book"] if market == "stocks" else ["momentum_portfolio:crypto", "crypto_trend"]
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


def market_of(key: str) -> str:
    return {"core_book": "stocks", "crypto_trend": "crypto"}.get(key) or key.split(":")[1]


def is_on(key: str) -> bool:
    if key in ("core_book", "crypto_trend"):
        return bool(get_param(f"strategies.{key}.enabled"))
    mp = get_param("strategies.momentum_portfolio")
    return bool(mp["enabled"] and mp["markets"].get(key.split(":")[1], True))


def _equities(store: BarStore, key: str, rows: list[dict]) -> tuple[pd.Series, pd.Series]:
    """(the portfolio, its benchmark) in daily values since the first saved decision."""
    market = market_of(key)
    schedule = {pd.Timestamp(r["decided_on"]): r["weights"] for r in rows}
    syms = set().union(*[set(r["weights"]) for r in rows])
    cost = cost_of(market)
    if key == "core_book":   # coins only trade on the ETFs' days here, as in the backtest
        closes = core_inputs(store)
        closes = {s: c.dropna() for s, c in book.align(closes).items()} if "SPY" in closes else closes
    elif key == "crypto_trend":
        closes = {s: c for s, c in crypto_trend_inputs(store).items() if s in syms or s in rows[0]["settings"].get("assets", [])}
    else:
        closes = load_closes(store, market, sorted(syms | {BENCH[market]}))
    start = pd.Timestamp(rows[0]["decided_on"])
    held = {s: c for s, c in closes.items() if s in syms}
    bands = {"band_abs": kept_as(get_param("strategies.core_book"))["band"]} if key == "core_book" else {"band": band()}
    if not held:  # every decision so far was cash
        held = {BENCH[market]: closes[BENCH[market]]} if BENCH[market] in closes else {}
    eq, _ = pf.run_schedule(held, schedule, cost, **bands) if held else (pd.Series(dtype=float), 0.0)
    if key == "crypto_trend":
        assets = {s: c for s, c in closes.items() if s in rows[0]["settings"].get("assets", [])}
        first = [s for s, c in assets.items() if not c.loc[:start].dropna().empty]
        beq, _ = pf.run_schedule(assets, {start: {s: 1 / len(first) for s in first}}, cost) if first else (pd.Series(dtype=float), 0)
    else:
        b = closes.get(BENCH[market])
        beq = (b / b.loc[:start].dropna().iloc[-1]) if b is not None and not b.loc[:start].dropna().empty else pd.Series(dtype=float)
    return eq[eq.index >= start] if len(eq) else eq, beq[beq.index >= start] if len(beq) else beq


def track(conn, store: BarStore) -> dict[str, dict]:
    """Live results per portfolio since its first saved decision, next to its benchmark."""
    out = {}
    for key in KEYS:
        rows = db.portfolio_decisions(conn, key)
        empty = {"started_on": None, "decisions": 0, "points": [], "benchmark_points": [], "total_return": None,
                 "benchmark_return": None, "max_drawdown": None, "days": 0, "verdict": "not_started",
                 "benchmark": "equal-weight buy & hold" if key == "crypto_trend" else BENCH[market_of(key)], "holdings": {}}
        if not rows:
            out[key] = empty
            continue
        eq, beq = _equities(store, key, rows)
        start = pd.Timestamp(rows[0]["decided_on"])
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


def _share(key: str, rows: list[dict], days: pd.DatetimeIndex) -> pd.Series:
    """The part of the capital this portfolio had each day, as saved with its decisions. A portfolio switched off since
    counts until its next decision was due."""
    s = pd.Series({pd.Timestamp(r["decided_on"]): float(r["settings"].get("capital_pct") or 0) / 100 for r in rows})
    s = s.reindex(days.union(s.index)).ffill().reindex(days).fillna(0.0)
    if not is_on(key):
        s[days > pd.Timestamp(rows[-1]["decided_on"]) + pd.Timedelta(days=40 if key.endswith("stocks") else 8)] = 0.0
    return s


def plan_curve(conn, store: BarStore) -> pd.Series:
    """All portfolios together, each at the share of the capital it had that day, in daily values from 1; what no portfolio held is
    counted as cash without interest."""
    parts = {k: rows for k in KEYS if (rows := db.portfolio_decisions(conn, k))}
    curves = {k: eq for k, rows in parts.items() if len(eq := _equities(store, k, rows)[0])}
    if not curves:
        return pd.Series(dtype=float)
    starts = [c.index[0] for c in curves.values()]
    # a new installation gets its crypto a day or more before its stocks: SPY must not run ahead while most of the money had no plan yet
    start = max(s for s in starts if (s - min(starts)).days <= FIRST_WEEK)
    days = pd.DatetimeIndex(sorted(set().union(*[c.index for c in curves.values()])))
    days = days[days >= start]
    ret = pd.Series(0.0, index=days)
    for k, c in curves.items():
        r = c.reindex(days).ffill().pct_change().fillna(0.0)
        ret = ret + r * _share(k, parts[k], days).shift(1).fillna(0.0)
    return (1 + ret).cumprod()


def live_account(conn, store: BarStore) -> dict:
    """The plan next to SPY: the record that shows whether the whole thing makes money."""
    spy = load_closes(store, "stocks", ["SPY"]).get("SPY")
    empty = {"started_on": None, "days": 0, "total_return": None, "benchmark_return": None, "max_drawdown": None,
             "benchmark": "SPY", "points": [], "benchmark_points": [], "verdict": "not_started"}
    eq = plan_curve(conn, store)
    if eq.empty or spy is None:
        return empty
    days, start = eq.index, eq.index[0]
    base = spy.loc[:start].dropna()
    beq = (spy / base.iloc[-1]).reindex(days).ffill().fillna(1.0) if len(base) else pd.Series(1.0, index=days)
    n = (days[-1] - start).days
    total, bench = float(eq.iloc[-1] - 1), float(beq.iloc[-1] - 1)
    return {**empty, "started_on": start.date().isoformat(), "days": n, "total_return": total, "benchmark_return": bench,
            "max_drawdown": float((eq / eq.cummax() - 1).min()), "points": _downsample(eq), "benchmark_points": _downsample(beq),
            "verdict": "too_early" if n < TOO_EARLY_DAYS else "ahead" if total > bench else "behind"}
