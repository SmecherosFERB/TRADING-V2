"""Daily run for one market: universe → bars → regime → setups → odds → plan → score → store → track."""
from __future__ import annotations

import contextvars
import logging
import os
import sqlite3
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from types import ModuleType, SimpleNamespace

import pandas as pd

from app import alpaca_portfolios, db
from app.config import get_param, strategy_scope
from app.engine import mybook
from app.engine.context import EVENT_HORIZON_DAYS, build_context
from app.engine.costs import cost_of
from app.engine.odds import monte_carlo, setup_stats, symbol_history
from app.engine.plan import build_plan
from app.engine.portfolio_track import core_symbols
from app.engine.positions import news_alerts, price_alerts
from app.engine.regime_crypto import compute_crypto_regime
from app.engine.regime_stocks import compute_stock_regime
from app.engine.scoring import apply_gate, base_action, decide_status, pick_odds, score_signal
from app.engine.setups import SETUPS
from app.engine.tracker import update_outcomes
from app.engine.validation import build_validation
from app.indicators import sma
from app.logs import run_context
from app.models import Market, RegimeResult, Signal
from app.providers import macro as macro_module
from app.providers.base import SourceError, seconds_until_a_source_reopens
from app.providers.context import (
    fetch_dilution_news,
    fetch_earnings_dates,
    fetch_news,
    fetch_sentiment,
)
from app.providers.crypto import fetch_crypto_daily
from app.providers.enrich import SymbolNotFound, fetch_profile
from app.providers.filings import fetch_filings
from app.providers.newsfeed import lookup_name
from app.providers.stocks import fetch_stock_daily
from app.providers.universe import get_universe
from app.quality import check_bars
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
    fetch_earnings: Callable = fetch_earnings_dates
    fetch_news: Callable = fetch_news
    fetch_sentiment: Callable = fetch_sentiment
    fetch_dilution_news: Callable | None = fetch_dilution_news
    fetch_filings: Callable | None = fetch_filings
    fetch_profile: Callable | None = fetch_profile
    fetch_second: Callable | None = None  # second price source for the cross-check (the app sets it; tests don't)
    context_delay: float = 0.3  # seconds between per-symbol context requests (rate limits)


def enabled_setups(market: Market | None = None) -> list[str]:
    """Signal strategies that are on (for `market`, when given): strategies.<id>.enabled and .markets."""
    out = []
    for n in SETUPS:
        s = get_param(f"strategies.{n}")
        if s.get("enabled", True) and (market is None or s.get("markets", {}).get(market, True)):
            out.append(n)
    return out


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


RETRY_PAUSE = 2.0  # seconds before the retry pass (lets a rate limit cool down)
MAX_BREAKER_WAIT = 130.0  # the retry pass waits at most this long for a paused source to come back
MAX_SKIPPED_LISTED = 100  # the run summary lists this many skipped symbols (the count is always complete)
INCOMPLETE_SHARE = 0.10  # more skipped than this → the run is marked incomplete and catch-up tries again


def _skip_reason(e: Exception) -> str:
    text = f"all sources failed — {e}" if isinstance(e, SourceError) else f"{type(e).__name__}: {e}"
    return text[:300]


def _update_bars(market: Market, symbols: list[str], ctx: Context, session=None
                 ) -> tuple[dict[str, pd.DataFrame], list[str], dict]:
    """Bars for every symbol: up-to-date caches cost no request, failures get one slower retry pass, and the
    returned report says where the bars came from and why anything was skipped."""
    fetch = ctx.fetch_stock if market == "stocks" else ctx.fetch_crypto
    workers = ctx.max_workers if market == "stocks" else min(4, ctx.max_workers)
    started = time.monotonic()
    bars: dict[str, pd.DataFrame] = {}
    reasons: dict[str, str] = {}

    def one(sym: str) -> pd.DataFrame:
        return ctx.store.update(market, sym, lambda start: fetch(sym, start), ctx.now, session=session)

    def run(todo: list[str], n_workers: int) -> None:
        with ThreadPoolExecutor(max_workers=max(1, n_workers)) as ex:
            futs = {ex.submit(contextvars.copy_context().run, one, s): s for s in todo}
            for f in as_completed(futs):
                sym = futs[f]
                try:
                    df = f.result()
                except Exception as e:  # noqa: BLE001
                    reasons[sym] = _skip_reason(e)
                    continue
                if df is None or df.empty:
                    reasons[sym] = "no data"
                    continue
                bars[sym] = df  # kept even if stale (positions, tracking), but retried and reported
                if session is not None and df.index[-1].date() < session:
                    src = ctx.store.last_source.get((market, sym), "the source")
                    reasons[sym] = f"no bar for {session.isoformat()} from {src}"
                else:
                    reasons.pop(sym, None)

    run(symbols, workers)
    retry = sorted(reasons)
    if retry:
        # wait for a paused source (breaker) to come back, else the retry pass would fail the same way
        pause = max(RETRY_PAUSE, min(seconds_until_a_source_reopens(), MAX_BREAKER_WAIT))
        log.info("retrying %d symbols after %.0f s", len(retry), pause)
        time.sleep(pause)
        run(retry, min(2, workers))
    for sym in sorted(reasons):
        log.warning("bars skipped for %s: %s", sym, reasons[sym])
    sources: dict[str, int] = {}
    for sym in bars:
        src = ctx.store.last_source.get((market, sym), "unknown")
        sources[src] = sources.get(src, 0) + 1
    skipped = sorted(reasons)
    report = {"sources": sources, "retried": len(retry), "seconds": round(time.monotonic() - started, 1),
              "skipped": [{"symbol": s, "reason": reasons[s]} for s in skipped[:MAX_SKIPPED_LISTED]],
              "skipped_count": len(skipped),
              "incomplete": bool(symbols) and len(skipped) / len(symbols) > INCOMPLETE_SHARE}
    return bars, sorted(reasons), report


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


def _is_rate_limited(e: Exception) -> bool:
    resp = getattr(e, "response", None)
    return getattr(resp, "status_code", None) == 429


def _gather_context(market: Market, shortlist: list[dict], ctx: Context, session) -> dict:
    """Earnings / news / sentiment for the shortlist. Failures never block a signal."""
    lookback = get_param("news.lookback_days")
    symbols = sorted({i["cand"].symbol for i in shortlist})
    earnings: dict = {}
    earnings_down = False
    if market == "stocks" and symbols:
        try:
            earnings = ctx.fetch_earnings(symbols, session)
        except Exception as e:  # noqa: BLE001
            log.warning("earnings unavailable: %s", e)
            earnings_down = True
    per_symbol: dict[str, dict] = {}
    stocktwits_off = False
    news_failures = 0  # consecutive; after 3 the news sources are skipped for the rest of the run
    dilution_failures = 0  # same, for the separate 30-day dilution search
    filing_failures = 0  # same, for the SEC filing list
    profile_failures = 0  # same, for the sector lookup
    for k, sym in enumerate(symbols):
        if k and ctx.context_delay:
            time.sleep(ctx.context_delay)
        unavailable = ["earnings"] if earnings_down else []
        news = None
        if news_failures >= 3:
            unavailable.append("news")
        else:
            try:
                news = ctx.fetch_news(sym, market, ctx.now, lookback)
                news_failures = 0
            except Exception as e:  # noqa: BLE001
                news_failures += 1
                unavailable.append("news")
                log.warning("news unavailable for %s: %s", sym, e)
                if news_failures == 3:
                    log.warning("news sources failing repeatedly; skipping them for the rest of the run")
        if (market == "stocks" and ctx.fetch_dilution_news is not None and news_failures < 3
                and dilution_failures < 3):
            try:
                extra = ctx.fetch_dilution_news(sym, ctx.now)
                dilution_failures = 0
                seen = {n["title"] for n in news or []}
                news = sorted((news or []) + [n for n in extra if n["title"] not in seen],
                              key=lambda n: n["published"], reverse=True)
            except Exception as e:  # noqa: BLE001
                dilution_failures += 1
                log.warning("dilution news unavailable for %s: %s", sym, e)
                if dilution_failures == 3:
                    log.warning("dilution search failing repeatedly; skipping it for the rest of the run")
        filings = None
        if market == "stocks" and ctx.fetch_filings is not None:
            if filing_failures >= 3:
                unavailable.append("filings")
            else:
                try:
                    filings = ctx.fetch_filings(sym)
                    filing_failures = 0
                except Exception as e:  # noqa: BLE001
                    filing_failures += 1
                    unavailable.append("filings")
                    log.warning("SEC filings unavailable for %s: %s", sym, e)
                    if filing_failures == 3:
                        log.warning("SEC filing list failing repeatedly; skipping it for the rest of the run")
        sector = None
        if market == "stocks" and ctx.fetch_profile is not None and profile_failures < 3:
            try:
                sector = (ctx.fetch_profile(sym) or {}).get("sector") or None
                profile_failures = 0
            except SymbolNotFound:
                profile_failures = 0  # the source works; it just has no profile for this symbol
            except Exception as e:  # noqa: BLE001
                profile_failures += 1
                log.warning("sector unavailable for %s: %s", sym, e)
        sentiment = None
        if stocktwits_off:
            unavailable.append("stocktwits")
        else:
            try:
                sentiment = ctx.fetch_sentiment(sym, market)
                db.add_sentiment_snapshot(ctx.conn, market, sym, session, sentiment["msgs_per_hour"])
            except Exception as e:  # noqa: BLE001
                unavailable.append("stocktwits")
                if _is_rate_limited(e):
                    stocktwits_off = True
                    log.warning("stocktwits rate limited; skipping it for the rest of the run")
                else:
                    log.warning("sentiment unavailable for %s: %s", sym, e)
        baseline, days = db.sentiment_baseline(ctx.conn, market, sym, session)
        per_symbol[sym] = {"news": news, "sentiment": sentiment, "baseline": baseline, "days": days,
                           "unavailable": unavailable, "filings": filings, "sector": sector}
    try:
        events = db.list_events(ctx.conn, market=market, start=session,
                                end=session + timedelta(days=EVENT_HORIZON_DAYS))
    except Exception as e:  # noqa: BLE001
        log.warning("catalyst calendar unavailable: %s", e)
        events = []
    out = {}
    for item in shortlist:
        c = item["cand"]
        d = per_symbol[c.symbol]
        out[(c.symbol, c.setup)] = build_context(c, earnings.get(c.symbol), d["news"], d["sentiment"],
                                                 d["baseline"], d["days"], d["unavailable"], events,
                                                 filings=d["filings"])
        out[(c.symbol, c.setup)][0]["sector"] = d["sector"]
    return out


def pick_setup_odds(conn, market: Market, setup: str, bucket: str):
    """Market-state bucket if it has enough cases, else all states; else the larger of the two."""
    need = get_param("odds.min_setup_cases")
    own = db.get_setup_stats(conn, market, setup, bucket)
    if own is not None:
        own.bucket = own.bucket or bucket
    if own is not None and own.n >= need:
        return own
    every = db.get_setup_stats(conn, market, setup, "all") if bucket != "all" else None
    if every is not None:
        every.bucket = "all"
    if every is not None and every.n >= need:
        return every
    cands = [x for x in (own, every) if x is not None]
    return max(cands, key=lambda x: x.n) if cands else None


def _bull_bucket(benchmark: pd.DataFrame | None) -> str:
    if benchmark is None or len(benchmark) < 200:
        return "all"
    c = benchmark["close"]
    return "bull" if c.iloc[-1] > sma(c, 200).iloc[-1] else "bear"


def _refresh_setup_stats(market: Market, bars: dict[str, pd.DataFrame], universe: list[str],
                         benchmark, ctx: Context) -> bool:
    updated = db.setup_stats_updated(ctx.conn, market)
    max_age = timedelta(days=get_param("odds.setup_stats_max_age_days"))
    rules = _rules_fingerprint(market)
    if (updated is not None and datetime.now(UTC) - updated < max_age
            and not db.setup_stats_has_legacy(ctx.conn, market)
            and db.get_meta(ctx.conn, f"stats_rules.{market}") == rules):  # unknown (first run after update) = changed
        return False
    histories = [(s, bars[s]) for s in universe if s in bars]
    names = enabled_setups(market)
    db.drop_setup_stats_except(ctx.conn, market, names)
    for name in names:
        rows: list[dict] = []
        db.save_setup_stats(ctx.conn, market, name, setup_stats(histories, name, market, benchmark, collect=rows))
        try:
            db.save_validation(ctx.conn, market, name,
                               build_validation(rows, ctx.now.date(), get_param("validation.recent_years"),
                                                get_param("odds.shrink_k", market)))
        except Exception:  # noqa: BLE001 - validation is informational
            log.exception("validation records failed for %s %s", market, name)
    db.set_meta(ctx.conn, f"stats_rules.{market}", rules)
    return True


def _rules_fingerprint(market: Market) -> str:
    """Hash of every setting that changes simulated trades; a change (new defaults after an update, or an Admin
    change) forces universe statistics to be recomputed on the next run."""
    import hashlib
    import json

    from app.settings_schema import STATS_PATHS

    eff = {k: get_param(k, market) for k in STATS_PATHS}
    return hashlib.sha256(json.dumps(eff, sort_keys=True, default=str).encode()).hexdigest()[:16]


def _redownload(market: Market, sym: str, ctx: Context) -> pd.DataFrame | None:
    """Replace a symbol's stored history with a fresh full download (best effort)."""
    fetch = ctx.fetch_stock if market == "stocks" else ctx.fetch_crypto
    try:
        df, _source = fetch(sym, None)
    except Exception as e:  # noqa: BLE001
        log.warning("full re-download failed for %s: %s", sym, e)
        return None
    if df is None or df.empty:
        return None
    ctx.store.save(market, sym, df)
    log.info("re-downloaded full history for %s after a data error", sym)
    return df


def _check_quality(market: Market, bars: dict[str, pd.DataFrame], benchmarks: set[str], session, run_id: int,
                   ctx: Context, summary: dict) -> None:
    """Drop symbols whose recent bars are broken (benchmarks are kept and only logged); store every issue."""
    rows: list[dict] = []
    errors, warnings = 0, 0
    for sym in sorted(bars):
        try:
            issues = check_bars(bars[sym], market, session)
            if any(i["severity"] == "error" for i in issues) and sym not in benchmarks:
                fresh = _redownload(market, sym, ctx)  # a stored bad tick would otherwise stay for ~300 bars
                if fresh is not None:
                    bars[sym] = fresh
                    issues = check_bars(fresh, market, session)
        except Exception as e:  # noqa: BLE001 - a checker bug must not stop the run
            log.warning("data check failed for %s: %s", sym, e)
            continue
        if not issues:
            continue
        rows += [{**i, "symbol": sym} for i in issues]
        if any(i["severity"] == "error" for i in issues):
            errors += 1
            if sym in benchmarks:
                log.warning("benchmark %s has data errors; used anyway: %s", sym,
                            "; ".join(i["detail"] for i in issues if i["severity"] == "error"))
            else:
                log.warning("skipping %s: %s", sym, "; ".join(i["detail"] for i in issues if i["severity"] == "error"))
                del bars[sym]
        else:
            warnings += 1
    if rows:
        db.save_data_issues(ctx.conn, run_id, market, rows)
    summary.update(data_errors=errors, data_warnings=warnings)


MAX_NAME_LOOKUPS = 40  # per run; names are kept, so only new symbols are looked up


def _save_names(market: Market, ctx: Context, symbols: list[str]) -> None:
    """Store full names for today's signal symbols that don't have one yet (best effort, never fails the run)."""
    try:
        missing = [s for s in symbols if s not in db.get_names(ctx.conn, market, symbols)][:MAX_NAME_LOOKUPS]
        found = {s: n for s in missing if (n := lookup_name(s, market))}
        if found:
            db.put_names(ctx.conn, market, found)
    except Exception:  # noqa: BLE001 - names are cosmetic
        log.warning("name lookup failed", exc_info=True)


def _refresh_waiting_earnings(market: Market, ctx: Context, session) -> int:
    """Earnings dates for stock signals still waiting for their entry: a company may announce its date after the signal
    appeared, and the earnings guard re-checks it every time the actions are read (best effort)."""
    if market != "stocks":
        return 0
    waiting = [o for o in db.open_outcomes(ctx.conn) if o["state"] == "pending" and o["market"] == "stocks"]
    if not waiting:
        return 0
    try:
        found = ctx.fetch_earnings(sorted({o["symbol"] for o in waiting}), session)
    except Exception as e:  # noqa: BLE001
        log.warning("earnings unavailable for waiting signals: %s", e)
        return 0
    n = 0
    for o in waiting:
        if (day := found.get(o["symbol"])) is not None:
            db.set_signal_earnings(ctx.conn, o["signal_id"], day.isoformat())
            n += 1
    return n


def _crosscheck(market: Market, bench: str, ctx: Context, summary: dict) -> None:
    """The benchmark's and your open positions' last closes vs a second, independent source (best effort)."""
    if ctx.fetch_second is None:
        return
    from app.engine.crosscheck import run_crosscheck

    held = [p["symbol"] for p in db.list_positions(ctx.conn, "open") if p["market"] == market][:5]
    res = run_crosscheck(market, [bench, *[s for s in held if s != bench]], ctx.store, ctx.fetch_second)
    if res["mismatches"]:
        summary["source_mismatch"] = res["mismatches"]
        log.warning("price sources disagree: %s", "; ".join(res["mismatches"]))
    if res["unavailable"]:
        log.info("cross-check: no second opinion for %s", ", ".join(res["unavailable"]))


def _check_stale(market: Market, bench: str, session, ctx: Context, summary: dict) -> None:
    """Stale-data alarm (design 2026-12-23, G6): the benchmark's newest stored bar too far behind the session."""
    from app.alerts import is_stale, sessions_behind

    b = ctx.store.load(market, bench)
    if b is None or b.empty:
        summary["stale_data"] = f"no {bench} prices stored"
        log.warning("stale data: no %s bars", bench)
        return
    last = b.index[-1].date()
    if is_stale(last, session, market):
        summary["stale_data"] = f"newest {bench} bar is from {last} ({sessions_behind(last, session, market)} sessions behind)"
        log.warning("stale data: %s", summary["stale_data"])


def _check_positions(market: Market, ctx: Context, session) -> int:
    """SELL / review alerts for open positions of this market (prices, filings, news, earnings; best effort)."""
    positions = [p for p in db.list_positions(ctx.conn, "open") if p["market"] == market]
    if not positions:
        return 0
    earnings: dict = {}
    if market == "stocks":
        try:
            earnings = ctx.fetch_earnings(sorted({p["symbol"] for p in positions}), session)
        except Exception as e:  # noqa: BLE001
            log.warning("earnings unavailable for positions: %s", e)
    new = 0
    for p in positions:
        try:
            new += _position_alerts(p, market, ctx, session, earnings)
        except Exception:  # noqa: BLE001 - one bad item must not fail the run
            log.exception("position check failed for %s", p["symbol"])
    return new


def _position_alerts(p: dict, market: Market, ctx: Context, session, earnings: dict) -> int:
    """Store new alerts for one open position: prices first, then filings/news/earnings (best effort)."""
    alerts = price_alerts(p, ctx.store.load(market, p["symbol"]), get_param("odds.max_bars"))
    new = sum(1 for a in alerts if db.add_alert(ctx.conn, p["id"], a))
    filings = news = None
    if market == "stocks" and ctx.fetch_filings is not None:
        try:
            filings = ctx.fetch_filings(p["symbol"])
        except Exception as e:  # noqa: BLE001
            log.warning("filings unavailable for position %s: %s", p["symbol"], e)
    try:
        news = ctx.fetch_news(p["symbol"], market, ctx.now, get_param("news.lookback_days"))
    except Exception as e:  # noqa: BLE001
        log.warning("news unavailable for position %s: %s", p["symbol"], e)
    for a in news_alerts(p, filings, news, earnings.get(p["symbol"]), session):
        if db.add_alert(ctx.conn, p["id"], a):
            new += 1
            log.info("position alert %s: %s", p["symbol"], a["text"])
    return new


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
        tracked |= {p["symbol"] for p in db.list_positions(ctx.conn, "open") if p["market"] == market}
        # the Core book's assets are downloaded with the market (never scanned for signals)
        extras = set(core_symbols()[market]) if get_param("strategies.core_book.enabled") else set()
        again = f"{market}_dividends_redone"             # once: histories saved while small dividends were missed
        if market == "stocks" and not db.get_meta(ctx.conn, again):
            ctx.store.stale_history |= {(market, s) for s in extras | set(benchmarks)}
            db.set_meta(ctx.conn, again, session.isoformat())
        bars, failed, report = _update_bars(market, sorted(set(universe) | set(benchmarks) | tracked | extras), ctx, session)
        summary.update(updated=len(bars), failed_symbols=failed, bars=report)
        _check_quality(market, bars, set(benchmarks) | extras, session, run_id, ctx, summary)
        _check_stale(market, benchmarks[0], session, ctx, summary)
        _crosscheck(market, benchmarks[0], ctx, summary)
        for (mk, sym), factor in list(ctx.store.adjustments.items()):
            if mk == market:
                db.rescale_open_signals(ctx.conn, mk, sym, factor)
                db.rescale_open_positions(ctx.conn, mk, sym, factor)
                mybook.rescale(ctx.conn, mk, sym, factor, session)
                alpaca_portfolios.rescale(ctx.conn, mk, sym, factor)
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
        shortlist: list[dict] = []

        for sym in universe:
            df = bars.get(sym)
            if df is None or df.empty or df.index[-1].date() != session:
                continue
            for name in enabled_setups(market):
                with strategy_scope(name):  # this strategy's own settings only
                    setup = SETUPS[name]
                    sig = setup.signals(df, market)
                    if not sig.iloc[-1]:
                        continue
                    cand = setup.candidate(df, len(df) - 1, sym, market)
                    plan, sizing = build_plan(cand, regime, settings["capital"], get_param("risk.per_trade_pct", market))
                    odds_sym = symbol_history(df, name, market)
                    odds_sym.mc_target_first = monte_carlo(df, plan.entry, plan.stop, plan.target_2r,
                                                           p["max_bars"], p["mc_paths"], p["mc_lookback"],
                                                           p["mc_seed"])
                    odds_setup = pick_setup_odds(ctx.conn, market, name, bucket)
                    chosen = pick_odds(odds_sym, odds_setup, market)
                    score, _ = score_signal(cand, rs.get(sym, 0.0), chosen, regime, market, direction=cand.direction)
                    bucket_odds = db.get_setup_stats(ctx.conn, market, name, bucket) if bucket != "all" else None
                    pre_status, pre_reasons = decide_status(score, chosen, regime, vetoes=[], direction=cand.direction)
                    if pre_status is not None:
                        pre_status, _ = apply_gate(pre_status, pre_reasons, bucket_odds, market)
                    if pre_status is None:
                        continue
                    shortlist.append({"cand": cand, "plan": plan, "odds_sym": odds_sym, "odds_setup": odds_setup,
                                      "chosen": chosen, "rs": rs.get(sym, 0.0), "pre_status": pre_status,
                                      "sizing": sizing, "bucket_odds": bucket_odds})

        contexts = _gather_context(market, shortlist, ctx, session)
        for item in shortlist:
            with strategy_scope(item["cand"].setup):
                cand = item["cand"]
                context, vetoes, points = contexts[(cand.symbol, cand.setup)]
                score, breakdown = score_signal(cand, item["rs"], item["chosen"], regime, market, sentiment=points,
                                                direction=cand.direction)
                # A veto only "counts" (and is tracked) if it blocked a trade the app would otherwise allow.
                counted = bool(vetoes) and item["pre_status"] in ("confirmed", "watch")
                status, reasons = decide_status(score, item["chosen"], regime, vetoes=vetoes if counted else [],
                                                direction=cand.direction)
                if status is None:
                    continue
                status, reasons = apply_gate(status, reasons, item["bucket_odds"], market)
                if vetoes and not counted:
                    reasons = reasons + vetoes
                context["vetoed"] = counted
                context["score_weights"] = dict(get_param("scoring.weights", market))  # shown as each part's maximum
                action = base_action(status, score, item["chosen"], regime.entries, cand.direction)
                db.upsert_signal(ctx.conn, run_id, Signal(cand, item["plan"], item["odds_sym"], item["odds_setup"],
                                                          score, breakdown, status, reasons, context=context,
                                                          vetoed=counted, sizing=item["sizing"], action=action,
                                                          exit_mode=get_param("plan.exit_mode", market),
                                                          direction=cand.direction, odds_used=item["chosen"]))
                log.info("signal %s %s %s score %.1f%s", cand.symbol, cand.setup, status, score,
                         " (vetoed)" if counted else "")
                counts[status] += 1
        summary["signals"] = counts
        _save_names(market, ctx, sorted({item["cand"].symbol for item in shortlist}))
        costs = {"stocks": cost_of("stocks"), "crypto": cost_of("crypto")}
        summary["outcomes_updated"] = update_outcomes(ctx.conn, ctx.store, costs)
        try:   # the signals next to random picks of the same day (informational, never fails the run)
            from app.engine.chance import update as update_chance

            summary["compared_with_chance"] = update_chance(ctx.conn, ctx.store, market)
        except Exception:  # noqa: BLE001
            log.exception("comparison with chance failed")
        summary["position_alerts"] = _check_positions(market, ctx, session)
        summary["earnings_refreshed"] = _refresh_waiting_earnings(market, ctx, session)
        try:  # live tracking of the portfolio strategies: save the new rebalance decisions (never rewritten)
            from app.engine.portfolio_track import record_decisions

            summary["portfolio_decisions"] = [d["key"] for d in record_decisions(ctx.conn, ctx.store, market, session)]
        except Exception:  # noqa: BLE001 - never fails the run
            log.exception("portfolio decisions could not be saved")
        db.finish_run(ctx.conn, run_id, "ok", summary)
        log.info("run finished: %s", summary)
        db.prune_logs(ctx.conn)
        return summary
    except Exception as e:
        summary["error"] = f"{type(e).__name__}: {e}"
        db.finish_run(ctx.conn, run_id, "failed", summary)
        log.exception("run failed: %s", summary["error"])
        raise
