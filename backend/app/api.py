"""FastAPI app: REST API for the dashboard + static frontend."""
from __future__ import annotations

import dataclasses
import json
import logging
import os
import re
from collections import defaultdict
from contextlib import asynccontextmanager
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Literal
from zoneinfo import ZoneInfo

from fastapi import Depends, FastAPI, HTTPException, Query
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse, Response
from pydantic import BaseModel, Field, field_validator

from app import db
from app.admin_api import make_admin_router
from app.config import get_param, set_overrides, strategy_scope
from app.engine.actions import apply_limits, open_risk, strategy_of
from app.engine.context import EVENT_HORIZON_DAYS
from app.engine.insights import insights
from app.engine.pipeline import Context
from app.engine.plan import resize
from app.engine.positions import position_metrics, positions_summary, price_alerts
from app.engine.validation import agg, calibration
from app.export import export_filename, render_signal_markdown
from app.logs import install_logging
from app.models import MARKETS
from app.performance import MIN_TRADES, performance, report_html
from app.providers.base import source_status
from app.providers.context import fetch_news_between
from app.providers.enrich import (
    build_enrichment,
    fetch_insiders,
    fetch_profile,
    fetch_session,
    market_levels,
)
from app.providers.newsfeed import check_news, lookup_name
from app.providers.stocks import fetch_stock_daily
from app.scheduler import Runner, catch_up, setup_scheduler
from app.store import BarStore

log = logging.getLogger(__name__)
DEFAULT_DATA = Path(__file__).resolve().parent.parent / "var"
DEFAULT_STATIC = Path(__file__).resolve().parent.parent.parent / "frontend" / "dist"
SYMBOL_RE = re.compile(r"^[A-Z0-9.\-]{1,15}$")
CLOSED = ("target", "stop", "expired", "trail")
LEGACY_ZONES = {"Neutru": "Neutral", "Prudent": "Cautious", "necunoscut": "unknown"}


def today_ny(now: datetime | None = None) -> date:
    """Calendar date in New York: an event dated today stays "upcoming" until midnight there, not UTC."""
    return (now or datetime.now(UTC)).astimezone(ZoneInfo("America/New_York")).date()


class EventIn(BaseModel):
    market: Literal["stocks", "crypto"]
    symbol: str
    day: date
    kind: Literal["clinical", "conference", "regulatory", "other"]
    note: str = Field(min_length=1, max_length=200)
    block: bool = True

    @field_validator("symbol")
    @classmethod
    def _symbol(cls, v: str) -> str:
        v = v.strip().upper()
        if not SYMBOL_RE.match(v):
            raise ValueError(f"Invalid symbol: {v}")
        return v

    @field_validator("note")
    @classmethod
    def _note(cls, v: str) -> str:
        return " ".join(v.split())


class PositionIn(BaseModel):
    signal_id: int
    entry: float = Field(gt=0)
    qty: float = Field(gt=0)
    opened_at: date
    note: str = Field(default="", max_length=200)


class StopPatch(BaseModel):
    stop: float = Field(gt=0)


class ClosePosition(BaseModel):
    exit_price: float = Field(gt=0)
    closed_at: date


class PortfolioFill(BaseModel):
    key: str
    symbol: str
    side: Literal["buy", "sell"]
    qty: float = Field(gt=0, allow_inf_nan=False)
    price: float = Field(gt=0, allow_inf_nan=False)


class PortfolioFills(BaseModel):
    fills: list[PortfolioFill] = Field(min_length=1, max_length=100)
    traded_on: date


class SettingsPatch(BaseModel):
    capital: float | None = Field(default=None, gt=0)
    risk_pct: float | None = Field(default=None, gt=0, le=5)
    watchlist_stocks: list[str] | None = None
    watchlist_crypto: list[str] | None = None

    @field_validator("watchlist_stocks", "watchlist_crypto")
    @classmethod
    def _symbols(cls, v):
        if v is None:
            return v
        out = []
        for s in v:
            s = s.strip().upper()
            if not s:
                continue
            if not SYMBOL_RE.match(s):
                raise ValueError(f"Invalid symbol: {s}")
            if s not in out:
                out.append(s)
        return out


def _agg(items: list[dict]) -> dict:
    rs = [i["r"] for i in items if i["r"] is not None]
    wins = [r for r in rs if r > 0]
    n = len(rs)
    return {"n": n, "wins": len(wins), "win_rate": round(len(wins) / n, 4) if n else None,
            "expectancy": round(sum(rs) / n, 4) if n else None,
            "avg_r": round(sum(wins) / len(wins), 4) if wins else None}


def create_app(data_dir: Path | None = None, start_scheduler: bool = True, runner: Runner | None = None,
               static_dir: Path | None = None) -> FastAPI:
    data = Path(data_dir or os.environ.get("TV2_DATA_DIR") or DEFAULT_DATA)
    db_path = data / "trading.db"
    store = BarStore(data / "bars")
    boot = db.connect(db_path)
    db.migrate_market_overrides(boot)
    db.migrate_strategy_overrides(boot)  # after it: crypto exit copies are moved per strategy too
    db.migrate_earnings_overrides(boot)
    db.migrate_tax_overrides(boot)
    db.migrate_core_book(boot)
    set_overrides(db.get_overrides(boot))
    db.prune_logs(boot)
    boot.close()
    install_logging(db_path)
    static = Path(static_dir or os.environ.get("TV2_STATIC_DIR") or DEFAULT_STATIC)

    def ctx_factory(market: str) -> Context:
        from app.engine.crosscheck import second_opinion
        return Context(store=store, conn=db.connect(db_path), now=datetime.now(UTC), fetch_second=second_opinion)

    run_ctl = runner or Runner(ctx_factory)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        sched = None
        if start_scheduler and os.environ.get("TV2_SCHEDULER", "1") != "0":  # TV2_SCHEDULER=0: no daily runs (tests)
            sched = setup_scheduler(run_ctl, lambda: db.connect(db_path), store)
            sched.start()
            app.state.sched = sched
            conn = db.connect(db_path)
            try:
                catch_up(run_ctl, conn, datetime.now(UTC))
            finally:
                conn.close()
        yield
        if sched:
            sched.shutdown(wait=False)

    app = FastAPI(title="TRADING-V2", lifespan=lifespan)
    app.state.sched = None
    app.add_middleware(GZipMiddleware, minimum_size=2000, compresslevel=5)     # lists are large, phones are slow
    app.include_router(make_admin_router(db_path, store, run_ctl, lambda: app.state.sched))

    def get_conn():
        conn = db.connect(db_path)
        try:
            yield conn
        finally:
            conn.close()

    @app.get("/api/health")
    def health():
        return {"ok": True, "demo": os.environ.get("TV2_DEMO") == "1"}

    @app.get("/api/regime")
    def regime(conn=Depends(get_conn)):
        out = {m: db.latest_regime(conn, m) for m in MARKETS}
        for r in out.values():
            if r:
                r["zone"] = LEGACY_ZONES.get(r["zone"], r["zone"])
        return out

    def _latest_all(conn) -> list[dict]:
        out = []
        for m in MARKETS:
            if (d := db.latest_signal_date(conn, m)) is not None:
                out += db.list_signals(conn, market=m, signal_date=d)
        return out

    def _with_actions(conn, rows: list[dict]) -> list[dict]:
        """Actions after portfolio limits, allocated over all of today's signals (not just the rows asked for)."""
        settings = db.get_settings(conn)
        positions = db.list_positions(conn, "open")
        latest = _latest_all(conn)
        ids = {r["id"] for r in latest}
        missing = [r for r in rows if r["id"] not in ids]  # older signals: allocated after today's
        from app.engine.health import paused
        alloc = {r["id"]: r["action_now"] for r in apply_limits(latest, positions, settings, after=missing, paused=paused(conn))}
        return [{**r, "action_now": alloc[r["id"]]} for r in rows]

    def _with_names(conn, rows: list[dict]) -> list[dict]:
        """Full names from the database (never waits on the network)."""
        known: dict[tuple[str, str], str] = {}
        for m in {r["market"] for r in rows}:
            for sym, name in db.get_names(conn, m, sorted({r["symbol"] for r in rows if r["market"] == m})).items():
                known[(m, sym)] = name
        return [{**r, "name": known.get((r["market"], r["symbol"]))} for r in rows]

    def _name_or_lookup(conn, market: str, symbol: str) -> str | None:
        """The stored name, or one lookup (TradingView / CoinGecko) that is then stored."""
        name = db.get_names(conn, market, [symbol]).get(symbol)
        if name is None and (name := lookup_name(symbol, market)):
            db.put_names(conn, market, {symbol: name})
        return name

    def _last_close(market: str, symbol: str) -> tuple[float | None, str | None]:
        bars = store.load(market, symbol)
        if bars is None or bars.empty:
            return None, None
        return float(bars["close"].iloc[-1]), bars.index[-1].date().isoformat()

    def _position_out(p: dict) -> dict:
        if p["status"] == "closed":  # realised: no need to read its price history
            return {**p, **position_metrics(p, None, p.get("closed_at") or p["opened_at"]), "last_date": None}
        last, as_of = _last_close(p["market"], p["symbol"])
        if as_of and as_of < p["opened_at"]:               # bought after the last stored close: no price to compare with yet
            last, as_of = None, None
        today = as_of or datetime.now(UTC).date().isoformat()
        return {**p, **position_metrics(p, last, today), "last_date": as_of}

    @app.get("/api/positions")
    def positions_list(conn=Depends(get_conn)):
        settings = db.get_settings(conn)
        open_ = [_position_out(p) for p in db.list_positions(conn, "open")]
        closed = [_position_out(p) for p in db.list_positions(conn, "closed")]
        risk = open_risk(open_)
        summary = positions_summary(closed)
        # every signal strategy has its own limits: the page shows their sum (each strategy's are in Admin → Strategies)
        from app.engine.pipeline import enabled_setups
        lims = []
        for sid in enabled_setups():
            with strategy_scope(sid):
                lims.append(get_param("risk"))
        lim = {"max_open_risk_pct": round(sum(x["max_open_risk_pct"] for x in lims), 2),
               "max_positions": sum(int(x["max_positions"]) for x in lims)} if lims else get_param("risk")
        open_, closed = _with_names(conn, open_), _with_names(conn, closed)
        from app.engine.actions import free_cash, portfolio_reserve_pct
        reserve = portfolio_reserve_pct() if get_param("account.reserve_portfolios") else 0.0
        return {"open": open_, "closed": closed, "summary": summary,
                "risk": {"open_risk": risk, "open_risk_pct": round(risk / float(settings["capital"]) * 100, 2),
                         "max_pct": lim["max_open_risk_pct"], "positions": len(open_),
                         "max_positions": lim["max_positions"]},
                "cash": {"free": round(free_cash(open_, float(settings["capital"])), 2), "portfolio_pct": reserve,
                         "check": bool(get_param("account.cash_check"))}}

    @app.get("/api/account/equity")
    def account_equity(conn=Depends(get_conn)):
        """Your account's value day by day, from the positions you recorded (the hero on Today)."""
        import pandas as pd

        from app.engine.account import account_curve

        capital = float(db.get_settings(conn)["capital"])
        positions = db.list_positions(conn)
        closes = {}
        for p in positions:
            bars = store.load(p["market"], p["symbol"])
            if bars is not None and not bars.empty:
                since = pd.Series(bars["close"].to_numpy(), index=bars.index.date)
                closes[p["id"]] = since[since.index >= date.fromisoformat(p["opened_at"])]       # worth what you paid until that day's close
        from app.engine import mybook
        placed = mybook.trades(conn)                       # the portfolios' trades you confirmed count too
        book = mybook.as_positions(placed)
        out = account_curve(positions + book, closes | mybook.closes_for(placed, store), capital, today=datetime.now(UTC).date())
        out["contributions"] = mybook.grouped(out["contributions"], book)
        sold = sum(c["total"] for c in out["contributions"] if c["status"] == "closed")
        out["realized_pnl"], out["open_pnl"] = round(sold, 2), round(out["total_pnl"] - sold, 2)
        open_ = [p for p in positions if p["status"] == "open"]
        out["positions_open"] = len(open_) + len(mybook.holdings(placed))
        # after-tax estimate on realised profit, each market at its own rate (U5; per market 2026-12-23 G3)
        rates = {m: float(get_param(f"account.tax_pct_{m}") or 0) / 100 for m in ("stocks", "crypto")}
        realised = {m: sum(c["total"] for c in out["contributions"] if c["status"] == "closed" and c["market"] == m)
                    for m in rates}
        tax = sum(rates[m] * max(0.0, realised[m]) for m in rates)
        out["tax"] = {"stocks_pct": rates["stocks"] * 100, "crypto_pct": rates["crypto"] * 100, "amount": round(tax, 2)}
        out["tax_pct"] = rates["stocks"] * 100 if rates["stocks"] == rates["crypto"] else None
        out["after_tax_value"] = round(out["value"] - tax, 2) if any(rates.values()) else None
        out["open_risk_pct"] = round(open_risk(open_) / capital * 100, 2) if capital else 0.0
        return out

    @app.post("/api/positions")
    def positions_add(body: PositionIn, conn=Depends(get_conn)):
        s = db.get_signal(conn, body.signal_id)
        if s is None:
            raise HTTPException(404, "Signal not found")
        if any(p["signal_id"] == s["id"] for p in db.list_positions(conn)):
            raise HTTPException(409, "Position already recorded for this signal")
        if db.open_position_for(conn, s["market"], s["symbol"]):
            raise HTTPException(409, f"Already holding {s['symbol']}")
        if s.get("direction") == "short":
            if body.entry >= float(s["stop"]):
                raise HTTPException(422, f"Entry must be below the stop ({float(s['stop']):.2f}) for a short")
        elif body.entry <= float(s["stop"]):
            raise HTTPException(422, f"Entry must be above the stop ({float(s['stop']):.2f})")
        if body.opened_at < date.fromisoformat(s["signal_date"]):
            raise HTTPException(422, f"The buy date cannot be before the signal date ({s['signal_date']})")
        if body.opened_at > datetime.now(UTC).date() + timedelta(days=1):
            raise HTTPException(422, "The buy date cannot be in the future")
        sector = (s.get("context") or {}).get("sector")
        if not sector and s["market"] == "stocks":
            try:
                sector = (fetch_profile(s["symbol"]) or {}).get("sector") or None
            except Exception:  # noqa: BLE001 - best effort
                sector = None
        pid = db.add_position(conn, s, body.entry, body.qty, body.opened_at, sector, body.note)
        for a in price_alerts(db.get_position(conn, pid), store.load(s["market"], s["symbol"]),
                              get_param("odds.max_bars")):
            db.add_alert(conn, pid, a)
        log.info("position opened: %s %s @ %s × %s", s["market"], s["symbol"], body.entry, body.qty)
        return _position_out(db.get_position(conn, pid))

    def _pos_or_404(conn, pid: int) -> dict:
        p = db.get_position(conn, pid)
        if p is None:
            raise HTTPException(404, "Position not found")
        return p

    @app.post("/api/positions/{pid}/alerts/{alert_id}/dismiss")
    def positions_dismiss(pid: int, alert_id: int, conn=Depends(get_conn)):
        if not db.dismiss_alert(conn, pid, alert_id):
            raise HTTPException(404, "Alert not found")
        return {"dismissed": alert_id}

    @app.delete("/api/positions/{pid}")
    def positions_delete(pid: int, conn=Depends(get_conn)):
        """Remove a position recorded by mistake (it does not count in your results)."""
        if not db.delete_position(conn, pid):
            raise HTTPException(404, "Position not found")
        log.info("position %s deleted", pid)
        return {"deleted": pid}

    @app.patch("/api/positions/{pid}")
    def positions_stop(pid: int, body: StopPatch, conn=Depends(get_conn)):
        if _pos_or_404(conn, pid)["status"] != "open":
            raise HTTPException(409, "Position already closed")
        db.update_position_stop(conn, pid, body.stop)
        return _position_out(db.get_position(conn, pid))

    @app.post("/api/positions/{pid}/close")
    def positions_close(pid: int, body: ClosePosition, conn=Depends(get_conn)):
        p = _pos_or_404(conn, pid)
        if p["status"] != "open":
            raise HTTPException(409, "Position already closed")
        db.close_position(conn, pid, body.exit_price, body.closed_at)
        log.info("position closed: %s %s @ %s", p["market"], p["symbol"], body.exit_price)
        return _position_out(db.get_position(conn, pid))

    @app.get("/api/signals")
    def signals(market: str | None = None, status: str | None = None, date_: date | None = Query(None, alias="date"),
                conn=Depends(get_conn)):
        markets = [market] if market else list(MARKETS)
        out = []
        for m in markets:
            d = date_ or db.latest_signal_date(conn, m)
            if d is None:
                continue
            out += db.list_signals(conn, market=m, status=status, signal_date=d)
        for s in out:                                # the past cases and the headlines are only shown on the signal's own page
            s["odds_symbol"] = {**(s["odds_symbol"] or {}), "cases": []}
            if (s.get("context") or {}).get("news"):
                s["context"] = {**s["context"], "news": []}
        return sorted(_with_names(conn, _with_actions(conn, out)), key=lambda s: -(s["score"] or 0))

    @app.get("/api/signals/{signal_id}")
    def signal(signal_id: int, conn=Depends(get_conn)):
        s = db.get_signal(conn, signal_id)
        if s is None:
            raise HTTPException(404, "Signal not found")
        with strategy_scope(strategy_of(s["setup"])):  # the strategy's own risk, as its BUY action uses
            s["plan_now"] = resize(s, db.get_settings(conn))
        from app.engine.costs import order_costs
        s["costs_now"] = order_costs(s["market"], float(s["plan_now"]["qty"]) * float(s["entry"]))  # your real costs (U5)
        s = _with_actions(conn, [s])[0]
        s["position"] = next((p for p in db.list_positions(conn) if p["signal_id"] == s["id"]), None)
        s["insights"] = insights(s, store.load(s["market"], s["symbol"]))
        stored = (s.get("context") or {}).get("score_weights")  # weights at scoring time; older signals: today's
        s["score_max"] = {**(stored or get_param("scoring.weights", s["market"])), "sentiment": 10}
        s["name"] = _name_or_lookup(conn, s["market"], s["symbol"])
        return s

    @app.get("/api/portfolio/risk")
    def portfolio_risk_view(conn=Depends(get_conn)):
        from app.engine.portfolio_risk import portfolio_risk
        from app.engine.setups.base import clean

        settings = db.get_settings(conn)
        held, buys, prices = [], [], {}
        for p in db.list_positions(conn, "open"):
            last, _ = _last_close(p["market"], p["symbol"])
            sign = -1.0 if p.get("direction") == "short" else 1.0
            held.append({"symbol": p["symbol"], "market": p["market"],
                         "value": sign * float(p["qty"]) * float(last if last is not None else p["entry"])})
        for s in _with_actions(conn, _latest_all(conn)):
            a = s["action_now"]
            if a["action"] in ("buy", "buy_half", "short", "short_half") and a["qty"]:
                sign = -1.0 if a["action"].startswith("short") else 1.0
                buys.append({"signal_id": s["id"], "symbol": s["symbol"], "market": s["market"],
                             "value": sign * float(a["qty"]) * float(s["entry"])})
        for item in held + buys:
            if item["symbol"] not in prices:
                bars = store.load(item["market"], item["symbol"])
                if bars is not None and len(bars):
                    prices[item["symbol"]] = clean(bars)["close"]
        return portfolio_risk(held, buys, prices, float(settings["capital"]))

    _portfolio_cache: dict = {}

    @app.get("/api/portfolios")
    def portfolios(conn=Depends(get_conn)):
        """The portfolio strategies today: momentum (stocks, crypto), the Core book and the fast crypto trend."""
        import time as _time

        from app.engine.corebook.live import core_now
        from app.engine.mybook import capital_now
        from app.engine.portfolio_track import missing_prices
        from app.engine.portfolios import crypto_trend_now, momentum_now

        capital = capital_now(conn, store)
        mp, cb = get_param("strategies.momentum_portfolio"), get_param("strategies.core_book")
        ct = get_param("strategies.crypto_trend")
        gone = missing_prices(store, "core_book")
        spy = store.path("stocks", "SPY")                        # written by every stocks run
        key = (capital, repr(mp), repr(cb), repr(ct), tuple(gone), spy.stat().st_mtime if spy.exists() else 0)
        hit = _portfolio_cache.get("v")
        if hit and hit[0] == key and _time.time() - hit[1] < 600:
            return hit[2]

        from app.engine.portfolio_track import (
            PER_YEAR,
            core_inputs,
            crypto_trend_inputs,
            momentum_inputs,
            track,
        )

        live = track(conn, store)
        momentum = {}
        for m in ("stocks", "crypto"):
            p = mp[m]
            on = bool(mp["enabled"] and mp["markets"].get(m, True))
            universe, bench = momentum_inputs(store, m) if on else ({}, None)
            if not on:
                res = {"available": False, "enabled": False}
            elif bench is None:
                res = {"available": False, "enabled": True, "budget": round(capital * p["capital_pct"] / 100, 2)}
            else:
                res = {**momentum_now(universe, bench, {**p, "per_year": PER_YEAR[m]}, capital), "enabled": True}
            momentum[m] = {**res, "settings": p, "live": live[f"momentum_portfolio:{m}"]}
            momentum[f"{m}_research"] = mp["research"][m]
            momentum[f"{m}_brake_research"] = mp["brake_research"][m]
        core = ({**core_now({} if gone else core_inputs(store), cb["capital_pct"], capital, cb["band_pct"] / 100),
                 "enabled": True} if cb["enabled"]
                else {"available": False, "enabled": False, "assets": []})
        core.update(research=cb["research"], capital_pct=cb["capital_pct"], live=live["core_book"])
        fast = ({**crypto_trend_now(crypto_trend_inputs(store), ct, capital), "enabled": True} if ct["enabled"]
                else {"available": False, "enabled": False, "assets": []})
        fast.update(research=ct["research"], capital_pct=ct["capital_pct"], lookback_days=ct["lookback_days"],
                    live=live["crypto_trend"])
        out = {"momentum": momentum, "core": core, "crypto_trend": fast}
        _portfolio_cache["v"] = (key, _time.time(), out)
        return out

    @app.get("/api/portfolios/trades")
    def portfolio_trades(live: bool = True, conn=Depends(get_conn)):
        """The trades the portfolios ask for now, priced live, and what you confirmed you hold."""
        from app.engine import funds, mybook
        from app.engine.corebook.fees import yours
        from app.engine.hours import trading_hours
        from app.engine.portfolio_track import checked_next, waiting
        from app.providers.live import last_prices

        if funds.european():
            funds.fill_missing(store)
        late = waiting(store)
        try:
            prices = last_prices(mybook.wanted_symbols(conn, store)) if live else {}
            orders = [o for o in mybook.orders(conn, store, prices) if o["key"] not in late]
        except funds.NoFundPrice as e:
            orders, late = [], {**late, "funds": str(e)}
        capital = mybook.capital_now(conn, store)
        return {"fees": yours(capital), "orders": orders, "waiting": "; ".join(late.values()) or None, "funds": get_param("account.funds"), "holdings": mybook.held_now(conn, store),
                "capital": round(capital, 2), "checked_next": {k: d.isoformat() for k, d in checked_next().items() if any(o["key"] == k for o in orders)},
                "hours": trading_hours(get_param("account.funds"))}

    @app.post("/api/portfolios/trades")
    def portfolio_trades_placed(body: PortfolioFills, conn=Depends(get_conn)):
        from app.engine import mybook
        from app.engine.funds import NoFundPrice

        if body.traded_on > datetime.now(UTC).date() + timedelta(days=1):
            raise HTTPException(422, "The date cannot be in the future")
        try:
            return {"recorded": mybook.record(conn, store, [f.model_dump() for f in body.fills], body.traded_on)}
        except (ValueError, NoFundPrice) as e:
            raise HTTPException(409, str(e)) from e

    @app.delete("/api/portfolios/trades/last")
    def portfolio_trades_undo(conn=Depends(get_conn)):
        from app.engine import mybook

        return {"removed": mybook.undo(conn)}

    @app.get("/api/events")
    def events_list(symbol: str | None = None, market: Literal["stocks", "crypto"] | None = None,
                    upcoming: int = 0, conn=Depends(get_conn)):
        start = today_ny() if upcoming else None
        sym = symbol.strip().upper() if symbol and symbol.strip() else None
        return db.list_events(conn, symbol=sym, market=market, start=start)

    @app.post("/api/events")
    def events_add(body: EventIn, conn=Depends(get_conn)):
        eid = db.add_event(conn, body.market, body.symbol, body.day, body.kind, body.note, body.block)
        log.info("catalyst event added: %s %s %s %s", body.symbol, body.day, body.kind, body.note)
        return next(e for e in db.list_events(conn, symbol=body.symbol, market=body.market) if e["id"] == eid)

    @app.delete("/api/events/{event_id}")
    def events_delete(event_id: int, conn=Depends(get_conn)):
        if not db.delete_event(conn, event_id):
            raise HTTPException(404, "Event not found")
        return {"deleted": event_id}

    @app.get("/api/signals/{signal_id}/insiders")
    def signal_insiders(signal_id: int, conn=Depends(get_conn)):
        s = db.get_signal(conn, signal_id)
        if s is None or s["market"] != "stocks":
            raise HTTPException(404, "Insider data exists only for stocks")
        try:
            return fetch_insiders(s["symbol"])
        except Exception:  # noqa: BLE001 - best effort source
            log.warning("insider data unavailable for %s", s["symbol"], exc_info=True)
            raise HTTPException(503, "Insider data unavailable") from None

    @app.get("/api/signals/{signal_id}/bars")
    def signal_bars(signal_id: int, days: int = Query(250, ge=10, le=2000), conn=Depends(get_conn)):
        s = db.get_signal(conn, signal_id)
        if s is None:
            raise HTTPException(404, "Signal not found")
        df = store.load(s["market"], s["symbol"])
        if df is None:
            return []
        df = df.iloc[-days:]
        return [{"time": ts.date().isoformat(), "open": r.open, "high": r.high, "low": r.low,
                 "close": r.close, "volume": r.volume} for ts, r in df.iterrows()]

    @app.get("/api/signals/{signal_id}/export.md")
    def signal_export(signal_id: int, conn=Depends(get_conn)):
        s = db.get_signal(conn, signal_id)
        if s is None:
            raise HTTPException(404, "Signal not found")
        regime = db.regime_on(conn, s["market"], s["signal_date"])
        if regime:
            regime["zone"] = LEGACY_ZONES.get(regime["zone"], regime["zone"])
        bars = store.load(s["market"], s["symbol"])
        now = datetime.now(UTC)

        def etf_bars(sym: str):
            cached = store.load("stocks", sym)
            if cached is not None and not cached.empty and cached.index[-1].date().isoformat() >= s["signal_date"]:
                return cached
            return store.update("stocks", sym, lambda start: fetch_stock_daily(sym, start), now)

        try:
            enrichment = build_enrichment(s, bars, fetch_bars=etf_bars, fetch_dated=fetch_news_between,
                                              fetch_insiders=fetch_insiders,
                                              fetch_levels=lambda d: market_levels(store, d),
                                              fetch_session=fetch_session)
        except Exception:  # noqa: BLE001 - enrichment is best effort
            log.exception("export enrichment failed")
            enrichment = None
        sig_day = date.fromisoformat(s["signal_date"])
        events = db.list_events(conn, symbol=s["symbol"], market=s["market"], start=sig_day,
                                end=max(sig_day, now.date()) + timedelta(days=EVENT_HORIZON_DAYS))
        md = render_signal_markdown(s, bars, regime, now, os.environ.get("TV2_VERSION", "dev"),
                                    db.get_settings(conn), enrichment, events=events,
                                    position=next((p for p in db.list_positions(conn) if p["signal_id"] == s["id"]),
                                                  None))
        return Response(md, media_type="text/markdown; charset=utf-8",
                        headers={"Content-Disposition": f'attachment; filename="{export_filename(s)}"'})

    def _taken(conn, market: str | None, setup: str | None) -> list[dict]:
        return [r for r in db.closed_outcomes(conn, market, setup) if not r["vetoed"] and r["state"] in CLOSED]

    @app.get("/api/news/{market}/{symbol}")
    def news_check(market: Literal["stocks", "crypto"], symbol: str, hours: int = 24):
        sym = symbol.strip().upper()
        if not SYMBOL_RE.match(sym):
            raise HTTPException(422, "Invalid symbol")
        if hours not in (24, 48, 72, 168):
            raise HTTPException(422, "hours must be 24, 48, 72 or 168")
        return check_news(sym, market, hours)

    @app.get("/api/stats/trades")
    def stats_trades(market: str | None = None, setup: str | None = None, conn=Depends(get_conn)):
        return _with_names(conn, db.tracked_trades(conn, market, setup))

    @app.get("/api/stats/validation")
    def stats_validation(market: Literal["stocks", "crypto"] = "stocks", conn=Depends(get_conn)):
        stored = db.get_validation(conn, market)
        live = _taken(conn, market, None)
        need_sym, need_set = get_param("odds.min_cases"), get_param("odds.min_setup_cases")

        def predicted(r: dict) -> float | None:  # the odds the score used (stored; older signals: the old rule)
            if r.get("odds_used"):
                return r["odds_used"].get("win_rate")
            sym, st = r.get("odds_symbol") or {}, r.get("odds_setup") or {}
            if (sym.get("n") or 0) >= need_sym:
                return sym.get("win_rate")
            if (st.get("n") or 0) >= need_set:
                return st.get("win_rate")
            return None

        setups = {}
        for name in sorted(set(stored) | {r["setup"] for r in live}):
            rec = stored.get(name, {})
            setups[name] = {"periods": rec.get("periods"), "calibration": rec.get("calibration", []),
                            "n_trades": rec.get("n_trades", 0), "updated_at": rec.get("updated_at"),
                            "live": agg([r["r"] for r in live if r["setup"] == name])}
        pairs = [(p, r["r"] > 0) for r in live if (p := predicted(r)) is not None]
        return {"setups": setups, "live_calibration": calibration(pairs),
                "recent_years": get_param("validation.recent_years")}

    @app.get("/api/stats/performance")
    def stats_performance(market: str | None = None, setup: str | None = None, conn=Depends(get_conn)):
        return performance(_taken(conn, market, setup), db.get_settings(conn)["risk_pct"], market=market)

    @app.get("/api/stats/report.html")
    def stats_report(market: str | None = None, setup: str | None = None, conn=Depends(get_conn)):
        rows = _taken(conn, market, setup)
        if len(rows) < MIN_TRADES:
            raise HTTPException(404, "Not enough closed signals")
        html = report_html(rows, db.get_settings(conn)["risk_pct"], market=market)
        return Response(html, media_type="text/html; charset=utf-8",
                        headers={"Content-Disposition": 'attachment; filename="trading-v2-report.html"'})

    @app.get("/api/stats")
    def stats(market: str | None = None, setup: str | None = None, conn=Depends(get_conn)):
        all_rows = db.closed_outcomes(conn, market, setup)
        veto_groups = {"vetoed": [r for r in all_rows if r["vetoed"] and r["state"] in CLOSED],
                       "not_vetoed": [r for r in all_rows if not r["vetoed"] and r["state"] in CLOSED]}
        rows = [r for r in all_rows if not r["vetoed"]]
        zones = sorted(db.regime_zones(conn).items())

        def zone_for(market: str, day: str) -> str:
            best = "unknown"
            for (m, as_of), z in zones:
                if m == market and as_of <= day:
                    best = LEGACY_ZONES.get(z, z)
            return best

        closed = [r for r in rows if r["state"] in CLOSED]
        overall = _agg(closed)
        overall["not_triggered"] = sum(r["state"] == "not_triggered" for r in rows)
        overall["open"] = sum(r["state"] in ("pending", "open") for r in rows)
        groups: dict[str, dict[str, list]] = {"by_setup": defaultdict(list), "by_market": defaultdict(list),
                                              "by_zone": defaultdict(list), "by_status": defaultdict(list)}
        for r in closed:
            groups["by_setup"][r["setup"]].append(r)
            groups["by_market"][r["market"]].append(r)
            groups["by_status"][r["status"]].append(r)
            groups["by_zone"][zone_for(r["market"], r["signal_date"])].append(r)
        cum, equity = 0.0, []
        for r in sorted(closed, key=lambda x: x["exit_date"] or ""):
            cum += r["r"]
            equity.append({"date": r["exit_date"], "cum_r": round(cum, 4)})
        return {"overall": overall, **{k: {g: _agg(v) for g, v in d.items()} for k, d in groups.items()},
                "by_veto": {k: _agg(v) for k, v in veto_groups.items()}, "equity": equity}

    @app.post("/api/alerts/test")
    def alerts_test():
        """One test push to your ntfy topic (design 2026-12-23, G6)."""
        from app.alerts import send
        if not str(get_param("alerts.ntfy_topic") or "").strip():
            raise HTTPException(400, "Set your ntfy topic in Admin → Connections → Phone alerts first")
        if not send("TRADING-V2", "Test alert: your phone alerts work. You'll get one push after each run with news."):
            raise HTTPException(502, "The ntfy server did not accept the message — check the server address and your network")
        return {"sent": True}

    @app.get("/api/readiness")
    def go_live_readiness(conn=Depends(get_conn)):
        """Go-live checklist from your own paper-trading data (design 2026-12-23, G8)."""
        from app.engine.readiness import readiness
        return readiness(conn, store, today=datetime.now(UTC).date())

    @app.get("/api/journal/verify")
    def journal_verify(conn=Depends(get_conn)):
        """The tamper-proof signal journal: every entry's SHA-256 chain recomputed (design 2026-12-23, G1)."""
        v = db.verify_journal(conn)
        last = conn.execute("SELECT ts, hash FROM journal ORDER BY id DESC LIMIT 1").fetchone()
        return {**v, "last": last["ts"] if last else None, "last_hash": last["hash"] if last else None}

    @app.get("/api/journal.csv", response_class=PlainTextResponse)
    def journal_csv(conn=Depends(get_conn)):
        import csv
        import io
        buf = io.StringIO()
        w = csv.writer(buf)
        w.writerow(["id", "time_utc", "kind", "signal_id", "symbol", "market", "setup", "signal_date", "details",
                    "prev_hash", "hash"])
        for r in db.journal(conn):
            p = r["payload"]
            w.writerow([r["id"], r["ts"], r["kind"], r["signal_id"], p.get("symbol"), p.get("market"), p.get("setup"),
                        p.get("signal_date"), json.dumps(p, sort_keys=True), r["prev_hash"], r["hash"]])
        return PlainTextResponse(buf.getvalue(), headers={"Content-Disposition": 'attachment; filename="signal-journal.csv"'})

    @app.get("/api/account/test")
    def account_test():
        """The whole-account backtest (scripts/account_lab.py, point-in-time S&P 500 members; design 2026-12-12 U2)."""
        f = Path(__file__).resolve().parent / "research" / "account_test.json"
        if not f.exists():
            raise HTTPException(404, "No whole-account test yet")
        return json.loads(f.read_text(encoding="utf-8"))

    @app.get("/api/strategies/performance")
    def strategies_performance(conn=Depends(get_conn)):
        """Every strategy's live results side by side: the daily signals' tracked trades (in R) and your own closed
        positions per strategy, and the portfolios' live record since their first saved decision."""
        from app.engine.health import portfolio_warning, signal_health
        from app.engine.portfolio_track import TOO_EARLY_DAYS, live_account, track
        from app.engine.positions import positions_summary

        min_trades = 20
        names = {"pullback": "Trend pullback", "high52": "52-week high breakout", "momentum_burst": "Momentum burst"}
        from app.engine.chance import scoreboard
        health, chance = signal_health(conn), scoreboard(conn)
        closed_positions = db.list_positions(conn, "closed")
        out = []
        for sid, name in names.items():
            rows = [r for r in db.closed_outcomes(conn, setup=sid) if not r["vetoed"]]
            closed = sorted((r for r in rows if r["state"] in CLOSED and r["r"] is not None), key=lambda r: r["exit_date"] or "")
            cum = peak = dd = 0.0
            points = []
            for r in closed:
                cum += r["r"]
                peak, dd = max(peak, cum), min(dd, cum - max(peak, cum))
                points.append({"date": r["exit_date"], "cum_r": round(cum, 4)})
            agg = _agg(closed)
            live = {**agg, "total_r": round(cum, 4), "max_drawdown_r": round(dd, 4), "points": points,
                    "open": sum(r["state"] in ("pending", "open") for r in rows),
                    "first_signal": min((r["signal_date"] for r in rows), default=None)}
            verdict = ("not_started" if not rows else "too_early" if agg["n"] < min_trades
                       else "making_money" if (agg["expectancy"] or 0) > 0 else "losing")
            out.append({"id": sid, "name": name, "kind": "signals", "enabled": bool(get_param(f"strategies.{sid}.enabled")),
                        "live": live, "verdict": verdict,
                        "health": {m: health[(sid, m)] for m in ("stocks", "crypto")},
                        "money": bool(get_param(f"strategies.{sid}.money")),
                        "chance": {m: chance[(sid, m)] for m in ("stocks", "crypto")},
                        "positions": positions_summary([p for p in closed_positions if p.get("setup") == sid])})
        live = track(conn, store)
        mp, cb = get_param("strategies.momentum_portfolio"), get_param("strategies.core_book")
        mr, ct = mp["research"], get_param("strategies.crypto_trend")
        worst = {"momentum_portfolio:stocks": mr["stocks"]["max_dd"],
                 "momentum_portfolio:crypto": mr["crypto"]["max_dd"],
                 "core_book": cb["research"]["max_dd"], "crypto_trend": ct["research"]["max_dd"]}
        for key, name, on in (("momentum_portfolio:stocks", "Momentum portfolio — stocks", mp["enabled"] and mp["markets"]["stocks"]),
                              ("momentum_portfolio:crypto", "Momentum portfolio — crypto", mp["enabled"] and mp["markets"]["crypto"]),
                              ("core_book", "Core book", cb["enabled"]),
                              ("crypto_trend", "Fast crypto trend", get_param("strategies.crypto_trend.enabled"))):
            out.append({"id": key, "name": name, "kind": "portfolio", "enabled": bool(on), "live": live[key],
                        "verdict": live[key]["verdict"], "warning": portfolio_warning(live[key], worst.get(key))})
        return {"strategies": out, "account": live_account(conn, store), "min_trades": min_trades, "min_days": TOO_EARLY_DAYS}

    @app.get("/api/trial")
    def trial(conn=Depends(get_conn)):
        """The live trial: what each member holds right now, its trades and its record (no money on it)."""
        from app.engine.trial.record import SYMBOLS, summary
        from app.providers.live import last_prices
        live = {s: q["price"] for (_, s), q in last_prices(SYMBOLS).items()}
        return {"enabled": bool(get_param("trial.enabled")), **summary(conn, store, datetime.now(UTC), live)}

    @app.get("/api/runs")
    def runs(conn=Depends(get_conn)):
        return {"runs": db.recent_runs(conn), "running": run_ctl.running(),
                "sources": [dataclasses.asdict(s) for s in source_status()]}

    @app.post("/api/runs/{market}", status_code=202)
    def start_run(market: str):
        if market not in MARKETS:
            raise HTTPException(422, "Unknown market")
        if not run_ctl.start(market):
            raise HTTPException(409, "A run for this market is already in progress")
        return {"started": True}

    @app.get("/api/settings")
    def get_settings(conn=Depends(get_conn)):
        return db.get_settings(conn)

    @app.put("/api/settings")
    def put_settings(patch: SettingsPatch, conn=Depends(get_conn)):
        return db.put_settings(conn, patch.model_dump(exclude_none=True))

    from app.alpaca import make_alpaca_router
    from app.pro.api import make_pro_router

    app.include_router(make_alpaca_router(db_path, store))  # Alpaca paper trading: stock BUYs and the portfolios

    app.include_router(make_pro_router(data / "crypto_pro.db"))  # Crypto Pro: its own database, nothing shared

    if static.is_dir() and (static / "index.html").exists():
        @app.get("/{path:path}", include_in_schema=False)
        def spa(path: str):
            if path.startswith("api/"):
                return JSONResponse({"detail": "Not Found"}, status_code=404)
            f = (static / path).resolve()
            asset = path.startswith("assets/")
            if not (path and f.is_file() and static.resolve() in f.parents):
                if asset:                              # a file from before an update: the open page then reloads itself (main.tsx)
                    return JSONResponse({"detail": "Not Found"}, status_code=404)
                f = static / "index.html"
            # pages are re-checked on every load (cheap: ETag), so an update shows at once; an asset's name changes with its content
            headers = {"Cache-Control": "public, max-age=31536000, immutable" if asset else "no-cache"} if asset or f.suffix == ".html" else None
            return FileResponse(f, headers=headers)

    return app
