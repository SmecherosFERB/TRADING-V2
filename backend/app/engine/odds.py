"""'Time Machine': replay every past occurrence of a setup + Monte Carlo odds.

Idea credited to day-trader-skill (MIT); reimplemented here on daily bars.
"""
from __future__ import annotations

from collections.abc import Iterable
from datetime import timedelta

import numpy as np
import pandas as pd

from app.config import get_param, strategy_scope
from app.engine.costs import cost_of
from app.engine.plan import compute_stop
from app.engine.setups import SETUPS
from app.engine.setups.base import clean
from app.indicators import atr, ema, sma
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
    *,
    mode: str = "fixed",
    direction: str = "long",
    ema20=None,
    atr=None,
    trail_max_bars: int = 40,
    chandelier_atr: float = 3.0,
    short_daily: float = 0.0,
    ended: bool = False,
    marks: list | None = None,
) -> TradeOutcome:
    """Simulate one trade on the bars after the signal.

    `target` is a fixed price (the plan's 2R level); if omitted it is entry ± target_r × risk. Exit modes: `fixed`
    (stop / target / time), `partial_trail` (half at the target, stop to entry, rest on a close through EMA20),
    `trail_ema20` (close through EMA20, no target) and `chandelier` (highest high − k·ATR trailing stop). Shorts
    mirror everything and pay `short_daily` per bar held. A stop and a target on the same bar count as the stop; a
    gap through a level exits at the open. `ended`: the stock or coin stopped trading after these bars, so a trade still
    open is closed at the last price instead of being left out. `marks` collects (day, value in R after costs) at every
    close while the trade is open.
    """
    o, h, lo_, c = (after[k].to_numpy(float) for k in ("open", "high", "low", "close"))
    n = len(after)
    if n == 0:
        return TradeOutcome("pending")
    sgn = 1.0 if direction == "long" else -1.0
    if entry_type == "next_open":
        e, entry = 0, o[0]
    else:
        hit = (lambda k: h[k] >= trigger) if sgn > 0 else (lambda k: lo_[k] <= trigger)
        e = next((k for k in range(min(trigger_bars, n)) if hit(k)), None)
        if e is None:
            return TradeOutcome("not_triggered" if n >= trigger_bars else "pending")
        entry = max(o[e], trigger) if sgn > 0 else min(o[e], trigger)
    entry_date = after.index[e].date()
    risk = sgn * (entry - stop)
    if target is None:
        target = entry + sgn * target_r * risk
    if risk <= 0 or (mode in ("fixed", "partial_trail") and sgn * (target - entry) <= 0):
        return TradeOutcome("not_triggered", entry_date=entry_date, entry_price=float(entry))
    limit = max_bars if mode == "fixed" else trail_max_bars

    def r_of(px: float) -> float:
        return sgn * (px - entry) / risk

    def adverse(t: int, level: float) -> float | None:
        """Exit price if the bar trades through `level` against the trade (open when it gaps through)."""
        if (sgn > 0 and lo_[t] <= level) or (sgn < 0 and h[t] >= level):
            return o[t] if t > e and sgn * (o[t] - level) <= 0 else level
        return None

    def favorable(t: int, level: float) -> float | None:
        if (sgn > 0 and h[t] >= level) or (sgn < 0 and lo_[t] <= level):
            return o[t] if t > e and sgn * (o[t] - level) >= 0 else level
        return None

    best = worst = entry
    half_r: float | None = None  # partial_trail: R banked on the first half
    level = stop
    for t in range(e, min(n, e + limit)):
        best = max(best, h[t]) if sgn > 0 else min(best, lo_[t])
        worst = min(worst, lo_[t]) if sgn > 0 else max(worst, h[t])
        state = exit_px = None
        if mode == "chandelier" and t > e and atr is not None:
            ext = (max(h[e:t]) - chandelier_atr * atr[t - 1]) if sgn > 0 else (min(lo_[e:t]) + chandelier_atr * atr[t - 1])
            if not np.isnan(ext):
                level = max(level, ext) if sgn > 0 else min(level, ext)
        if (px := adverse(t, level)) is not None:
            exit_px = px
            state = "stop" if half_r is None and level == stop else "trail"
        elif mode in ("fixed", "partial_trail") and half_r is None and (px := favorable(t, target)) is not None:
            if mode == "fixed":
                state, exit_px = "target", px
            else:
                half_r, level = r_of(px), entry
        if state is None and mode in ("partial_trail", "trail_ema20") and ema20 is not None \
                and (mode == "trail_ema20" or half_r is not None) and not np.isnan(ema20[t]) \
                and sgn * (c[t] - ema20[t]) < 0:
            state, exit_px = "trail", c[t]
        if state is None and (t == e + limit - 1 or (ended and t == n - 1)):
            state, exit_px = "expired", c[t]
        if state:
            held = t - e + 1
            r = r_of(exit_px) if half_r is None else 0.5 * half_r + 0.5 * r_of(exit_px)
            r -= cost * entry / risk
            if sgn < 0:
                r -= short_daily * held * entry / risk
            return TradeOutcome(state, entry_date, float(entry), after.index[t].date(), float(exit_px), round(r, 4),
                                round(r_of(best), 4), round(r_of(worst), 4), held)
        if marks is not None:
            now = r_of(c[t]) if half_r is None else 0.5 * half_r + 0.5 * r_of(c[t])
            marks.append((after.index[t], now - cost * entry / risk))
    return TradeOutcome("open", entry_date=entry_date, entry_price=float(entry),
                        mfe_r=round(r_of(best), 4), mae_r=round(r_of(worst), 4), bars_held=n - e)


def _params(market: Market) -> dict:
    p = get_param("odds")
    return {"target_r": p["target_r"], "max_bars": p["max_bars"], "trigger_bars": p["trigger_bars"],
            "cost": cost_of(market)}


def trade_rules(setup_name: str, market: Market) -> dict:
    """Exit rule of a setup: its strategy's own (or the market's) plan.exit_mode, odds.target_r, odds.max_bars, unless
    the setup has its own `setups.<name>.exit` (per market through crypto_overrides)."""
    with strategy_scope(setup_name):
        return _trade_rules(setup_name, market)


def _trade_rules(setup_name: str, market: Market) -> dict:
    rules = {"mode": get_param("plan.exit_mode", market), "target_r": get_param("odds.target_r", market),
             "max_bars": get_param("odds.max_bars", market)}
    try:
        own = get_param(f"setups.{setup_name}.exit", market)
    except KeyError:
        own = None
    if isinstance(own, dict):
        rules.update(own)
    return rules


def exit_kwargs(mode: str, market: Market, direction: str, bars: pd.DataFrame | None = None, start: int = 0) -> dict:
    """Keyword arguments for simulate_from_levels: exit mode, direction and the indicator arrays it needs
    (aligned with bars.iloc[start:])."""
    plan = get_param("plan", market)
    kw = {"mode": mode, "direction": direction, "trail_max_bars": plan["trail_max_bars"],
          "chandelier_atr": plan["chandelier_atr"], "short_daily": get_param("costs.short_daily")}
    if bars is not None and mode != "fixed":
        kw["ema20"] = ema(bars["close"], 20).to_numpy()[start:]
        kw["atr"] = atr(bars).to_numpy()[start:]
    return kw


def _trades(bars: pd.DataFrame, setup_name: str, market: Market, max_years: int, ended: bool = False
            ) -> tuple[list[dict], list]:
    """Completed simulated trades and the signal dates of buy stops that never triggered, under the strategy's own
    settings (exit rule, trailing limits)."""
    with strategy_scope(setup_name):
        return _trades_in_scope(bars, setup_name, market, max_years, ended)


def _trades_in_scope(bars: pd.DataFrame, setup_name: str, market: Market, max_years: int, ended: bool
                     ) -> tuple[list[dict], list]:
    b = clean(bars)
    setup = SETUPS[setup_name]
    sig = setup.signals(b, market).to_numpy().copy()
    if len(b) < 2:
        return [], []
    sig[-1] = False
    first_day = pd.Timestamp(b.index[-1].date() - timedelta(days=365 * max_years))
    kw = _params(market)
    rules = trade_rules(setup_name, market)
    kw.update(target_r=rules["target_r"], max_bars=rules["max_bars"])
    direction = getattr(setup, "direction", "long")
    sgn = 1.0 if direction == "long" else -1.0
    ex = exit_kwargs(rules["mode"], market, direction, b)
    e20, at = ex.pop("ema20", None), ex.pop("atr", None)
    trades: list[dict] = []
    not_triggered: list = []
    busy_until = -1
    positions = [int(i) for i in np.flatnonzero(sig) if b.index[i] >= first_day]
    cands = dict(zip(positions, setup.candidates(b, positions, "", market), strict=True))
    for i in positions:
        if i < busy_until:
            continue
        cand = cands[i]
        stop = compute_stop(cand.entry_ref, cand.structure_low, cand.atr, direction)
        trigger = cand.entry_ref if cand.entry_type == "buy_stop" else None
        target = cand.entry_ref + sgn * kw["target_r"] * abs(cand.entry_ref - stop)
        marks: list = []
        out = simulate_from_levels(b.iloc[i + 1:], cand.entry_type, trigger, stop, target=target, **kw, **ex,
                                   ema20=None if e20 is None else e20[i + 1:], atr=None if at is None else at[i + 1:],
                                   ended=ended, marks=marks)
        if out.state in ("pending", "open"):
            continue
        if out.state == "not_triggered":
            not_triggered.append(b.index[i].date())
            busy_until = i + kw["trigger_bars"] + 1
            continue
        busy_until = int(b.index.get_loc(pd.Timestamp(out.exit_date))) + 1
        trades.append({"signal_date": b.index[i].date(), "exit_date": pd.Timestamp(out.exit_date).date(),
                       "state": out.state, "r": out.r, "quality": cand.quality, "marks": marks,
                       "dollar_volume": cand.dollar_volume,
                       # stop distance as a share of the entry: how much cash a 1R position ties up (account lab)
                       "risk_frac": abs(cand.entry_ref - stop) / cand.entry_ref if cand.entry_ref else None,
                       # how far the fill landed past the planned entry, in planned R (gap at the open; 2026-12-23 G10)
                       "gap_r": (sgn * (out.entry_price - cand.entry_ref) / abs(cand.entry_ref - stop)
                                 if out.entry_price is not None and cand.entry_ref != stop else None)})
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
    trades = [{k: v for k, v in t.items() if k != "marks"} for t in trades]
    return _aggregate(trades, len(nt), get_param("odds.min_cases"), keep_cases=True)


def monte_carlo(bars: pd.DataFrame, entry: float, stop: float, target: float, max_bars: int = 20,
                n_paths: int = 10_000, lookback: int = 500, seed: int = 19) -> float | None:
    b = clean(bars).iloc[-(lookback + 1):]
    if len(b) < 101 or entry == stop:
        return None
    short = entry < stop
    prev = b["close"].shift(1)
    ratios = np.column_stack([(b[k] / prev).to_numpy() for k in ("high", "low", "close")])[1:]
    ratios = ratios[np.isfinite(ratios).all(axis=1)]
    rng = np.random.default_rng(seed)
    pick = ratios[rng.integers(0, len(ratios), size=(n_paths, max_bars))]  # (paths, bars, 3)
    closes = entry * np.cumprod(pick[:, :, 2], axis=1)
    prev_close = np.concatenate([np.full((n_paths, 1), entry), closes[:, :-1]], axis=1)
    if short:
        hit_stop = prev_close * pick[:, :, 0] >= stop
        hit_target = prev_close * pick[:, :, 1] <= target
    else:
        hit_stop = prev_close * pick[:, :, 1] <= stop
        hit_target = prev_close * pick[:, :, 0] >= target
    big = max_bars + 1
    t_stop = np.where(hit_stop.any(axis=1), hit_stop.argmax(axis=1), big)
    t_target = np.where(hit_target.any(axis=1), hit_target.argmax(axis=1), big)
    return round(float(np.mean(t_target < t_stop)), 4)


def setup_stats(histories: Iterable[tuple[str, pd.DataFrame]], setup_name: str, market: Market,
                benchmark: pd.DataFrame | None, collect: list | None = None, marks: bool = False) -> dict[str, OddsResult]:
    """Universe statistics per market-state bucket. With `collect`, every simulated trade is appended to it as
    {symbol, signal_date, exit_date, r, bucket} (used for out-of-sample and calibration records), with its daily value
    in R under `marks` if asked for (the whole-account test)."""
    years = get_param("odds.max_years")
    bull_flag = None
    if benchmark is not None and len(benchmark) > 200:
        bc = clean(benchmark)["close"]
        bull_flag = (bc > sma(bc, 200)).where(sma(bc, 200).notna())
    buckets: dict[str, list[dict]] = {"all": [], "bull": [], "bear": []}
    nts = {"all": 0, "bull": 0, "bear": 0}
    for _sym, bars in histories:
        # quiet for two weeks while the benchmark goes on: delisted
        ended = benchmark is not None and len(bars) > 0 and bars.index[-1] < benchmark.index[-1] - pd.Timedelta(days=14)
        trades, nt = _trades(bars, setup_name, market, years, ended)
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
                                "r": t["r"], "bucket": k, "quality": t["quality"],
                                "dollar_volume": t["dollar_volume"], "risk_frac": t.get("risk_frac"),
                                "gap_r": t.get("gap_r"), **({"marks": t["marks"]} if marks else {})})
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
