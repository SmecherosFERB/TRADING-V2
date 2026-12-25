"""/api/account: the value of your account day by day, and the money you add or take out."""
from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta

import pandas as pd
from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel, Field

from app import db
from app.config import get_param
from app.engine import money, mybook, tradebook
from app.engine.account import account_curve
from app.engine.actions import open_risk
from app.engine.expect import BILLS, expect
from app.providers import fx
from app.store import BarStore


class MoneyIn(BaseModel):
    on: date
    amount: float = Field(allow_inf_nan=False, ge=-1e9, le=1e9)      # negative: taken out


def make_account_router(get_conn: Callable, store: BarStore) -> APIRouter:
    r = APIRouter(prefix="/api/account")

    @r.get("/expect")
    def what_to_expect(start: float = Query(ge=0, le=1e9, allow_inf_nan=False), monthly: float = Query(0, ge=0, le=1e7, allow_inf_nan=False),
                       years: int = Query(10, ge=1, le=30), market_pct: float = Query(0, ge=0, le=100, allow_inf_nan=False)):
        """The range of ends for a starting sum and a monthly deposit, next to SPY and T-bills. `market_pct`: always kept in SPY."""
        b = store.load("stocks", "BIL")
        year = None if b is None or len(b) < 253 else float(b["close"].iloc[-1] / b["close"].iloc[-253] - 1)
        return expect(start, monthly, years, BILLS if year is None else min(max(year, 0.0), 0.15), market_pct / 100)

    @r.get("/equity")
    def account_equity(conn=Depends(get_conn)):
        """Your account's value day by day, from the positions you recorded (the hero on Today)."""
        capital = float(db.get_settings(conn)["capital"])
        positions = db.list_positions(conn)
        closes = {}
        for p in positions:
            bars = store.load(p["market"], p["symbol"])
            if bars is not None and not bars.empty:
                since = pd.Series(bars["close"].to_numpy(), index=bars.index.date)
                closes[p["id"]] = since[since.index >= date.fromisoformat(p["opened_at"])]       # worth what you paid until that day's close
        placed = mybook.trades(conn)                       # the portfolios' trades you confirmed count too
        book = mybook.as_positions(placed)
        rows = money.rows(conn)
        paid = [(date.fromisoformat(r["on"]), r["amount"]) for r in rows]
        out = account_curve(positions + book, closes | mybook.closes_for(placed, store), capital, today=datetime.now(UTC).date(), flows=paid)
        since = date.fromisoformat(out["since"]) if out["since"] else None
        spy = store.load("stocks", "SPY")
        out["spy"] = money.in_spy(out["points"], out["start"], [f for f in paid if since and f[0] > since],
                                  None if spy is None else pd.Series(spy["close"].to_numpy(dtype=float), index=spy.index.date).dropna())
        currency = get_param("account.currency")
        out["currency"] = currency
        out["own"] = money.in_currency(currency, out["value"], out["total_pct"], since, out["start"], [f for f in paid if since and f[0] > since], fx.rates(store, currency))
        out["money"] = rows
        out["contributions"] = mybook.grouped(out["contributions"], book)
        gains = mybook.realised(placed)                    # a holding sold in part counts with that part
        realised = {m: sum(c["total"] for c in out["contributions"] if c["status"] == "closed" and c["market"] == m and not c.get("portfolio"))
                    + sum(gains.get(t["id"], 0.0) for t in placed if (t["market"] == "crypto") == (m == "crypto")) for m in ("stocks", "crypto")}
        sold = sum(realised.values())
        out["realized_pnl"], out["open_pnl"] = round(sold, 2), round(out["total_pnl"] - sold, 2)
        open_ = [p for p in positions if p["status"] == "open"]
        out["positions_open"] = len(open_) + len(mybook.holdings(placed))
        # after-tax estimate on realised profit, each market at its own rate (U5; per market 2026-12-23 G3)
        rates = {m: float(get_param(f"account.tax_pct_{m}") or 0) / 100 for m in ("stocks", "crypto")}
        tax = sum(rates[m] * max(0.0, realised[m]) for m in rates)
        out["tax"] = {"stocks_pct": rates["stocks"] * 100, "crypto_pct": rates["crypto"] * 100, "amount": round(tax, 2)}
        out["tax_pct"] = rates["stocks"] * 100 if rates["stocks"] == rates["crypto"] else None
        out["after_tax_value"] = round(out["value"] - tax, 2) if any(rates.values()) else None
        out["open_risk_pct"] = round(open_risk(open_) / capital * 100, 2) if capital else 0.0
        return out

    @r.get("/trades")
    def your_trades(conn=Depends(get_conn)):
        rows = tradebook.lines(conn)
        return {"years": tradebook.by_year(rows), "trades": rows[::-1]}

    @r.get("/trades.csv", response_class=PlainTextResponse)
    def your_trades_csv(conn=Depends(get_conn)):
        return PlainTextResponse(tradebook.as_csv(tradebook.lines(conn)), media_type="text/csv",
                                 headers={"Content-Disposition": 'attachment; filename="my-trades.csv"'})

    @r.post("/money")
    def money_add(body: MoneyIn, conn=Depends(get_conn)):
        if body.on > datetime.now(UTC).date() + timedelta(days=1):       # it may already be tomorrow where you are
            raise HTTPException(422, "The date cannot be in the future")
        if round(body.amount, 2) == 0:
            raise HTTPException(422, "Enter an amount")
        try:
            return {"capital": money.add(conn, body.on, round(body.amount, 2))}
        except ValueError as e:
            raise HTTPException(422, str(e)) from None

    @r.delete("/money/{money_id}")
    def money_remove(money_id: int, conn=Depends(get_conn)):
        try:
            capital = money.remove(conn, money_id)
        except ValueError as e:
            raise HTTPException(422, str(e)) from None
        if capital is None:
            raise HTTPException(404, "Already removed")
        return {"capital": capital}

    return r
