"""'Time Machine': replay every past occurrence of a setup + Monte Carlo odds.

Idea credited to day-trader-skill (MIT); reimplemented here on daily bars.
"""
from __future__ import annotations

from collections.abc import Iterable
from datetime import timedelta

import numpy as np
import pandas as pd

from app.config import get_param
from app.engine.plan import compute_stop
from app.engine.setups import SETUPS
from app.engine.setups.base import clean
from app.indicators import sma
from app.models import EntryType, Market, OddsResult, TradeOutcome


def simulate_from_levels(
    after: pd.DataFrame,
    entry_type: EntryType,
    trigger: float | None,
    stop: float,
    target_r: float = 2.0,
    max_bars: int = 20,
    trigger_bars: int = 3,
    cost: float = 0.001,
    target: float | None = None,
) -> TradeOutcome:
    """Simulate one trade. `target` is a fixed price (the plan's 2R level); if omitted it is
    entry-relative (entry + target_r * risk)."""
    o, h, lo_, c = (after[k].to_numpy(float) for k in ("open", "high", "low", "close"))
    n = len(after)
    if n == 0:
        return TradeOutcome("pending")
    if entry_type == "next_open":
        e, entry = 0, o[0]
    else:
        e = next((k for k in range(min(trigger_bars, n)) if h[k] >= trigger), None)
        if e is None:
            return TradeOutcome("not_triggered" if n >= trigger_bars else "pending")
        entry = max(o[e], trigger)
    entry_date = after.index[e].date()
    if target is None:
        target = entry + target_r * (entry - stop)
    if entry <= stop or entry >= target:
        return TradeOutcome("not_triggered", entry_date=entry_date, entry_price=float(entry))
    risk = entry - stop
    hi, lo = entry, entry
    for t in range(e, min(n, e + max_bars)):
        first = t == e
        hi, lo = max(hi, h[t]), min(lo, lo_[t])
        exit_px = state = None
        if lo_[t] <= stop:
            state, exit_px = "stop", (o[t] if (not first and o[t] <= stop) else stop)
        elif h[t] >= target:
            state, exit_px = "target", (o[t] if (not first and o[t] >= target) else target)
        elif t == e + max_bars - 1:
            state, exit_px = "expired", c[t]
        if state:
            return _closed(state, entry_date, entry, after.index[t].date(), exit_px, risk, cost,
                           hi, lo, t - e + 1)
    return TradeOutcome("open", entry_date=entry_date, entry_price=float(entry),
                        mfe_r=round((hi - entry) / risk, 4), mae_r=round((lo - entry) / risk, 4),
                        bars_held=n - e)


def _closed(state, entry_date, entry, exit_date, exit_px, risk, cost, hi, lo, held) -> TradeOutcome:
    r = (exit_px - entry) / risk - cost * entry / risk
    return TradeOutcome(state, entry_date, float(entry), exit_date, float(exit_px), round(r, 4),
                        round((hi - entry) / risk, 4), round((lo - entry) / risk, 4), held)


def _params(market: Market) -> dict:
    p = get_param("odds")
    return {"target_r": p["target_r"], "max_bars": p["max_bars"], "trigger_bars": p["trigger_bars"],
            "cost": get_param(f"costs.{market}")}


def _trades(bars: pd.DataFrame, setup_name: str, market: Market, max_years: int) -> tuple[list[dict], list]:
    """Completed simulated trades and the signal dates of buy stops that never triggered."""
    b = clean(bars)
    setup = SETUPS[setup_name]
    sig = setup.signals(b, market).to_numpy().copy()
    if len(b) < 2:
        return [], []
    sig[-1] = False
    first_day = pd.Timestamp(b.index[-1].date() - timedelta(days=365 * max_years))
    kw = _params(market)
    trades: list[dict] = []
    not_triggered: list = []
    busy_until = -1
    positions = [int(i) for i in np.flatnonzero(sig) if b.index[i] >= first_day]
    cands = dict(zip(positions, setup.candidates(b, positions, "", market), strict=True))
    for i in positions:
        if i < busy_until:
            continue
        cand = cands[i]
        stop = compute_stop(cand.entry_ref, cand.structure_low, cand.atr)
        trigger = cand.entry_ref if cand.entry_type == "buy_stop" else None
        target = cand.entry_ref + kw["target_r"] * (cand.entry_ref - stop)
        out = simulate_from_levels(b.iloc[i + 1:], cand.entry_type, trigger, stop, target=target, **kw)
        if out.state in ("pending", "open"):
            continue
        if out.state == "not_triggered":
            not_triggered.append(b.index[i].date())
            busy_until = i + kw["trigger_bars"] + 1
            continue
        busy_until = int(b.index.get_loc(pd.Timestamp(out.exit_date))) + 1
        trades.append({"signal_date": b.index[i].date(), "exit_date": pd.Timestamp(out.exit_date).date(),
                       "state": out.state, "r": out.r})
    return trades, not_triggered


def _aggregate(trades: list[dict], not_triggered: int, min_cases: int, keep_cases: bool) -> OddsResult:
    n = len(trades)
    rs = [t["r"] for t in trades]
    wins = [r for r in rs if r > 0]
    return OddsResult(
        n=n,
        win_rate=round(len(wins) / n, 4) if n else None,
        avg_r=round(float(np.mean(wins)), 4) if wins else None,
        expectancy=round(float(np.mean(rs)), 4) if n else None,
        low_sample=n < min_cases,
        not_triggered=not_triggered,
        cases=trades[-50:] if keep_cases else [],
    )


def symbol_history(bars: pd.DataFrame, setup_name: str, market: Market, max_years: int | None = None
                   ) -> OddsResult:
    years = max_years or get_param("odds.max_years")
    trades, nt = _trades(bars, setup_name, market, years)
    return _aggregate(trades, len(nt), get_param("odds.min_cases"), keep_cases=True)


def monte_carlo(bars: pd.DataFrame, entry: float, stop: float, target: float, max_bars: int = 20,
                n_paths: int = 10_000, lookback: int = 500, seed: int = 19) -> float | None:
    b = clean(bars).iloc[-(lookback + 1):]
    if len(b) < 101 or entry <= stop:
        return None
    prev = b["close"].shift(1)
    ratios = np.column_stack([(b[k] / prev).to_numpy() for k in ("high", "low", "close")])[1:]
    ratios = ratios[np.isfinite(ratios).all(axis=1)]
    rng = np.random.default_rng(seed)
    pick = ratios[rng.integers(0, len(ratios), size=(n_paths, max_bars))]  # (paths, bars, 3)
    closes = entry * np.cumprod(pick[:, :, 2], axis=1)
    prev_close = np.concatenate([np.full((n_paths, 1), entry), closes[:, :-1]], axis=1)
    hit_stop = prev_close * pick[:, :, 1] <= stop
    hit_target = prev_close * pick[:, :, 0] >= target
    big = max_bars + 1
    t_stop = np.where(hit_stop.any(axis=1), hit_stop.argmax(axis=1), big)
    t_target = np.where(hit_target.any(axis=1), hit_target.argmax(axis=1), big)
    return round(float(np.mean(t_target < t_stop)), 4)


def setup_stats(histories: Iterable[tuple[str, pd.DataFrame]], setup_name: str, market: Market,
                benchmark: pd.DataFrame | None, collect: list | None = None) -> dict[str, OddsResult]:
    """Universe statistics per market-state bucket. With `collect`, every simulated trade is appended to it as
    {symbol, signal_date, exit_date, r, bucket} (used for out-of-sample and calibration records)."""
    years = get_param("odds.max_years")
    bull_flag = None
    if benchmark is not None and len(benchmark) > 200:
        bc = clean(benchmark)["close"]
        bull_flag = (bc > sma(bc, 200)).where(sma(bc, 200).notna())
    buckets: dict[str, list[dict]] = {"all": [], "bull": [], "bear": []}
    nts = {"all": 0, "bull": 0, "bear": 0}
    for _sym, bars in histories:
        trades, nt = _trades(bars, setup_name, market, years)
        nts["all"] += len(nt)

        def bucket_of(day):
            if bull_flag is None:
                return None
            flag = bull_flag.asof(pd.Timestamp(day))
            if flag is None or (isinstance(flag, float) and np.isnan(flag)):
                return None
            return "bull" if bool(flag) else "bear"

        for t in trades:
            buckets["all"].append(t)
            k = bucket_of(t["signal_date"])
            if k is not None:
                buckets[k].append(t)
            if collect is not None:
                collect.append({"symbol": _sym, "signal_date": t["signal_date"], "exit_date": t["exit_date"],
                                "r": t["r"], "bucket": k})
        for day in nt:
            if (k := bucket_of(day)) is not None:
                nts[k] += 1
    min_cases = get_param("odds.min_setup_cases")
    keys = ["all"] if bull_flag is None else ["all", "bull", "bear"]  # no benchmark: keep previous bull/bear
    out = {}
    for k in keys:
        res = _aggregate(buckets[k], nts[k], min_cases, keep_cases=False)
        res.bucket = k
        out[k] = res
    return out
