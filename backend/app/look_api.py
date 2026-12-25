"""/api/look: any stock or coin in plain numbers, whether the app follows it or not (the page Look up)."""
from __future__ import annotations

import logging
import re
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Literal
from zoneinfo import ZoneInfo

import requests
from fastapi import APIRouter, Depends, HTTPException, Query

from app import db
from app.alpaca_portfolios import BILLS
from app.config import get_param
from app.engine import mybook
from app.engine.funds import NoFundPrice, believable, stands_for
from app.engine.look import facts
from app.engine.portfolio_track import core_symbols
from app.providers import look
from app.providers.fx import in_dollars
from app.providers.live import last_prices
from app.store import BarStore, last_completed_session

log = logging.getLogger(__name__)
SYMBOL = re.compile(r"^[A-Z0-9.\-]{1,15}$")
CHART_DAYS = 520
ZONE = {"stocks": ZoneInfo("America/New_York"), "europe": ZoneInfo("Europe/London"), "crypto": UTC}


def _known(conn, text: str) -> list[dict]:
    """Matches among the names the app already has: works without the internet, and first in the list."""
    like = text.replace("%", "").replace("_", "")
    rows = conn.execute("SELECT market, symbol, name FROM names WHERE symbol LIKE ? OR name LIKE ? ORDER BY symbol <> ?, length(symbol) LIMIT 5",
                        (f"{like}%", f"%{like}%", text.upper())).fetchall()
    return [{"symbol": r["symbol"], "market": r["market"], "name": r["name"], "kind": "Coin" if r["market"] == "crypto" else "Stock", "where": None} for r in rows]


def _can_hold(market: str, symbol: str) -> list[str]:
    """The portfolios that hold this symbol when its trend is up."""
    core = market in core_symbols() and symbol in core_symbols()[market] and get_param("strategies.core_book.enabled")
    fast = market == "crypto" and get_param("strategies.crypto_trend.enabled") and get_param("strategies.crypto_trend.assets").get(symbol)
    return [n for n, yes in (("Core book", core), ("Fast crypto trend", fast)) if yes]


def day_change(close, live: dict | None, market: str) -> tuple[float, float]:
    """(price, change): since the last close while a newer price exists, otherwise what the last day did."""
    last, before = float(close.iloc[-1]), float(close.iloc[-2])
    if live:
        day = datetime.fromisoformat(live["at"]).astimezone(ZONE[market]).date()
        if day > close.index[-1].date() and believable(live["price"], last):
            return live["price"], live["price"] / last - 1
    return last, last / before - 1


def make_look_router(get_conn: Callable, store: BarStore, name_of: Callable) -> APIRouter:
    r = APIRouter(prefix="/api/look")

    def bars_of(market: str, symbol: str, now: datetime):
        """The app's own prices when they are up to date, otherwise a download that is not kept."""
        own = store.load(market, symbol)
        if own is not None and not own.empty and own.index[-1].date() >= last_completed_session(market, now):
            return own, "USD"
        try:
            got, currency = look.bars(market, symbol, now)
            if not got.empty:
                return got, currency
        except (requests.RequestException, ValueError, KeyError, TypeError, IndexError) as e:
            log.info("no prices to look at for %s: %s", symbol, e)
        if own is not None and not own.empty:
            return own, "USD"
        raise HTTPException(404, f"No prices found for {symbol}. Check the symbol, or try again in a minute if the price source is not answering.")

    def name(conn, market: str, symbol: str) -> str | None:
        if not look.is_foreign(symbol) and (known := name_of(conn, market, symbol)):
            return known
        try:
            return next((f["name"] for f in look.search(symbol) if (f["market"], f["symbol"]) == (market, symbol)), None)
        except (requests.RequestException, ValueError):
            return None

    @r.get("/search")
    def search(q: str = Query(min_length=1, max_length=40), conn=Depends(get_conn)):
        text = " ".join(q.split())
        found = _known(conn, text) if text else []
        try:
            found += look.search(text) if text else []
        except (requests.RequestException, ValueError) as e:
            log.info("symbol search unavailable: %s", e)
        return list({(f["market"], f["symbol"]): f for f in reversed(found)}.values())[::-1][:8]

    @r.get("/tape")
    def tape(conn=Depends(get_conn)):
        """Prices for the strip at the top: SPY, Bitcoin, Ethereum and what the portfolios hold or should hold."""
        try:
            wanted = [w for w in mybook.wanted_symbols(conn, store) if w[1] not in BILLS]
        except NoFundPrice:
            wanted = []
        symbols = list(dict.fromkeys([("stocks", "SPY"), ("crypto", "BTC"), ("crypto", "ETH"), *wanted]))
        live, out = last_prices(symbols), []
        for market, symbol in symbols:
            b = store.load(market, symbol)
            close = None if b is None else b["close"].dropna()
            if close is None or len(close) < 2:
                continue
            price, change = day_change(close, live.get((market, symbol)), market)
            us = stands_for(symbol) if market == "europe" else None
            out.append({"symbol": symbol, "market": "crypto" if market == "crypto" else "stocks", "look": us or symbol, "price": price, "change": round(change, 5)})
        return out

    @r.get("/{market}/{symbol}")
    def one(market: Literal["stocks", "crypto"], symbol: str, conn=Depends(get_conn)):
        sym, now = symbol.strip().upper(), datetime.now(UTC)
        if not SYMBOL.match(sym):
            raise HTTPException(422, "Invalid symbol")
        bars, currency = bars_of(market, sym, now)
        spy = None if (market, sym) == ("stocks", "SPY") else store.load("stocks", "SPY")
        try:
            dollars = in_dollars(store, bars["close"].dropna(), currency) if currency != "USD" else None
            out = facts(bars, spy, dollars)
        except ValueError as e:
            raise HTTPException(404, f"{sym} has {e}") from None
        live = {} if look.is_foreign(sym) else last_prices([(market, sym)])
        signal = conn.execute("SELECT id, setup, signal_date FROM signals WHERE market=? AND symbol=? ORDER BY signal_date DESC, id DESC LIMIT 1", (market, sym)).fetchone()
        watched = sym in db.get_settings(conn)[f"watchlist_{market}"]
        return out | {
            "symbol": sym, "market": market, "currency": currency, "grown_in": "USD" if currency == "USD" or dollars is not None else currency, "name": name(conn, market, sym), "live": live.get((market, sym)),
            "bars": [{"time": ts.date().isoformat(), "open": b.open, "high": b.high, "low": b.low, "close": b.close, "volume": b.volume}
                     for ts, b in bars.dropna(subset=["open", "high", "low", "close"]).fillna({"volume": 0}).iloc[-CHART_DAYS:].iterrows()],
            "app": {"holds": [{"portfolio": h["portfolio"], "value": h["value"]} for h in mybook.held_now(conn, store) if h["symbol"] == sym or h["stands_for"] == sym],
                    "position": any(p["symbol"] == sym and p["market"] == market for p in db.list_positions(conn, status="open")),
                    "signal": dict(signal) if signal else None, "scanned": store.load(market, sym) is not None, "watched": watched,
                    "can_hold": _can_hold(market, sym), "can_watch": not look.is_foreign(sym)}}

    return r
