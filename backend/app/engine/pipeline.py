"""Daily run for one market: universe → bars → regime → setups → odds → plan → score → store → track."""
from __future__ import annotations

import contextvars
import logging
import os
import sqlite3
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from types import ModuleType, SimpleNamespace

import pandas as pd

from app import db
from app.config import get_param
from app.engine.odds import monte_carlo, setup_stats, symbol_history
from app.engine.plan import build_plan
from app.engine.regime_crypto import compute_crypto_regime
from app.engine.regime_stocks import compute_stock_regime
from app.engine.scoring import decide_status, pick_odds, score_signal
from app.engine.setups import SETUPS
from app.engine.tracker import update_outcomes
from app.indicators import sma
from app.logs import run_context
from app.models import Market, RegimeResult, Signal
from app.providers import macro as macro_module
from app.providers.crypto import fetch_crypto_daily
from app.providers.stocks import fetch_stock_daily
from app.providers.universe import get_universe
from app.store import BarStore, last_completed_session

log = logging.getLogger(__name__)
CRYPTO_MAJORS = ["BTC", "ETH", "SOL", "XRP", "BNB", "DOGE", "ADA", "TRX", "LINK", "AVAX"]


@dataclass
class Context:
    store: BarStore
    conn: sqlite3.Connection
    now: datetime
    fetch_stock: Callable = fetch_stock_daily
    fetch_crypto: Callable = fetch_crypto_daily
    universe_fn: Callable = get_universe
    macro: ModuleType | SimpleNamespace = field(default=macro_module)
    max_workers: int = 8


def enabled_setups() -> list[str]:
    flags = get_param("setups.enabled")
    return [n for n in SETUPS if flags.get(n, True)]


def _safe(fn, *a):
    try:
        return fn(*a)
    except Exception as e:  # noqa: BLE001 - a missing input lowers regime confidence, never fails the run
        log.warning("input unavailable: %s: %s", getattr(fn, "__name__", fn), e)
        return None


def _universe(market: Market, ctx: Context, watchlist: list[str]) -> tuple[list[str], str]:
    try:
        syms, source = ctx.universe_fn(market, watchlist)
    except Exception:
        cached = sorted(p.stem.replace("_", ".") for p in (ctx.store.root / market).glob("*.parquet"))
        if not cached:
            raise
        syms, source = cached, "cache"
    limit = os.environ.get("TV2_UNIVERSE_LIMIT") or get_param("universe.symbol_limit") or None
    if limit and int(limit) > 0:
        keep = {w.upper() for w in watchlist}
        syms = sorted(set(syms[: int(limit)]) | (keep & set(syms)))
    return syms, source


def _update_bars(market: Market, symbols: list[str], ctx: Context) -> tuple[dict[str, pd.DataFrame], list[str]]:
    fetch = ctx.fetch_stock if market == "stocks" else ctx.fetch_crypto
    workers = ctx.max_workers if market == "stocks" else min(4, ctx.max_workers)
    bars: dict[str, pd.DataFrame] = {}
    failed: list[str] = []

    def one(sym: str) -> pd.DataFrame:
        return ctx.store.update(market, sym, lambda start: fetch(sym, start), ctx.now)

    with ThreadPoolExecutor(max_workers=workers) as ex:
        futs = {ex.submit(contextvars.copy_context().run, one, s): s for s in symbols}
        for f in as_completed(futs):
            sym = futs[f]
            try:
                df = f.result()
                if df is not None and not df.empty:
                    bars[sym] = df
                else:
                    failed.append(sym)
            except Exception as e:  # noqa: BLE001
                log.warning("bars failed for %s: %s", sym, e)
                failed.append(sym)
    return bars, sorted(failed)


def _regime(market: Market, bars: dict[str, pd.DataFrame], universe: list[str], ctx: Context,
            session) -> RegimeResult:
    m = ctx.macro
    if market == "stocks":
        return compute_stock_regime(_safe(m.fetch_breadth), _safe(m.fetch_uptrend), bars.get("SPY"),
                                    bars.get("QQQ"), _safe(m.fetch_vix), as_of=session)
    dom = _safe(m.fetch_btc_dominance)
    if dom is not None:
        db.add_dominance(ctx.conn, session, float(dom))
    majors = [s for s in CRYPTO_MAJORS if s in universe]
    funding = _safe(m.fetch_funding, majors) or {}
    alts = {s: b for s, b in bars.items() if s != "BTC" and s in universe}
    return compute_crypto_regime(bars.get("BTC"), alts, db.dominance_history(ctx.conn), funding,
                                 as_of=session)


def _rs_percentiles(market: Market, bars: dict[str, pd.DataFrame], universe: list[str]) -> dict[str, float]:
    n = get_param("scoring.rs_lookback")
    bench_sym = "SPY" if market == "stocks" else "BTC"
    bench = bars.get(bench_sym)

    def ret(b):
        return b["close"].iloc[-1] / b["close"].iloc[-n - 1] - 1 if b is not None and len(b) > n else None

    b_ret = ret(bench) or 0.0
    rets = {s: r - b_ret for s in universe if (r := ret(bars.get(s))) is not None}
    if not rets:
        return {}
    return pd.Series(rets).rank(pct=True).to_dict()


def _bull_bucket(benchmark: pd.DataFrame | None) -> str:
    if benchmark is None or len(benchmark) < 200:
        return "all"
    c = benchmark["close"]
    return "bull" if c.iloc[-1] > sma(c, 200).iloc[-1] else "bear"


def _refresh_setup_stats(market: Market, bars: dict[str, pd.DataFrame], universe: list[str],
                         benchmark, ctx: Context) -> bool:
    updated = db.setup_stats_updated(ctx.conn, market)
    max_age = timedelta(days=get_param("odds.setup_stats_max_age_days"))
    if updated is not None and datetime.now(UTC) - updated < max_age:
        return False
    histories = [(s, bars[s]) for s in universe if s in bars]
    names = enabled_setups()
    db.drop_setup_stats_except(ctx.conn, market, names)
    for name in names:
        db.save_setup_stats(ctx.conn, market, name, setup_stats(histories, name, market, benchmark))
    return True


def run_market(market: Market, ctx: Context) -> dict:
    session = last_completed_session(market, ctx.now)
    run_id = db.start_run(ctx.conn, market, session)
    with run_context(market, run_id):
        return _run(market, ctx, session, run_id)


def _run(market: Market, ctx: Context, session, run_id: int) -> dict:
    summary: dict = {"session_date": session.isoformat()}
    log.info("run started: %s session %s", market, session)
    try:
        settings = db.get_settings(ctx.conn)
        watchlist = settings.get(f"watchlist_{market}", [])
        universe, source = _universe(market, ctx, watchlist)
        benchmarks = get_param(f"universe.benchmarks.{market}")
        summary.update(universe=len(universe), universe_source=source)
        log.info("universe: %d symbols from %s", len(universe), source)

        tracked = {o["symbol"] for o in db.open_outcomes(ctx.conn) if o["market"] == market}
        bars, failed = _update_bars(market, sorted(set(universe) | set(benchmarks) | tracked), ctx)
        summary.update(updated=len(bars), failed_symbols=failed)
        for (mk, sym), factor in list(ctx.store.adjustments.items()):
            if mk == market:
                db.rescale_open_signals(ctx.conn, mk, sym, factor)
                ctx.store.adjustments.pop((mk, sym))

        regime = _regime(market, bars, universe, ctx, session)
        db.save_regime(ctx.conn, regime)
        summary["regime"] = regime.score

        benchmark = bars.get(benchmarks[0])
        summary["setup_stats_refreshed"] = _refresh_setup_stats(market, bars, universe, benchmark, ctx)
        bucket = _bull_bucket(benchmark)
        rs = _rs_percentiles(market, bars, universe)
        p = get_param("odds")
        counts = {"confirmed": 0, "watch": 0, "no_buy": 0}

        for sym in universe:
            df = bars.get(sym)
            if df is None or df.empty or df.index[-1].date() != session:
                continue
            for name in enabled_setups():
                setup = SETUPS[name]
                sig = setup.signals(df, market)
                if not sig.iloc[-1]:
                    continue
                cand = setup.candidate(df, len(df) - 1, sym, market)
                plan = build_plan(cand, regime, settings["capital"], settings["risk_pct"])
                odds_sym = symbol_history(df, name, market)
                odds_sym.mc_target_first = monte_carlo(df, plan.entry, plan.stop, plan.target_2r,
                                                       p["max_bars"], p["mc_paths"], p["mc_lookback"],
                                                       p["mc_seed"])
                odds_setup = db.get_setup_stats(ctx.conn, market, name, bucket)
                chosen = pick_odds(odds_sym, odds_setup)
                score, breakdown = score_signal(cand, rs.get(sym, 0.0), chosen, regime, market)
                status, reasons = decide_status(score, chosen, regime, vetoes=[])
                if status is None:
                    continue
                db.upsert_signal(ctx.conn, run_id, Signal(cand, plan, odds_sym, odds_setup, score,
                                                          breakdown, status, reasons))
                log.info("signal %s %s %s score %.1f", sym, name, status, score)
                counts[status] += 1
        summary["signals"] = counts
        costs = {"stocks": get_param("costs.stocks"), "crypto": get_param("costs.crypto")}
        summary["outcomes_updated"] = update_outcomes(ctx.conn, ctx.store, costs)
        db.finish_run(ctx.conn, run_id, "ok", summary)
        log.info("run finished: %s", summary)
        db.prune_logs(ctx.conn)
        return summary
    except Exception as e:
        summary["error"] = f"{type(e).__name__}: {e}"
        db.finish_run(ctx.conn, run_id, "failed", summary)
        log.exception("run failed: %s", summary["error"])
        raise
