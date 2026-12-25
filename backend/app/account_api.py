"""/api/account: the value of your account day by day, and the money you add or take out."""
from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel, Field

from app.config import get_param
from app.engine import money, tradebook
from app.engine.account_now import account_now
from app.engine.corebook.fees import yearly
from app.engine.expect import BILLS, expect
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
        fee, band = float(get_param("costs.per_order_usd") or 0), float(get_param("strategies.core_book.band_pct"))
        return {**expect(start, monthly, years, BILLS if year is None else min(max(year, 0.0), 0.15), market_pct / 100, fee, yearly(fee, band, 0)["orders"]), "fee": fee}

    @r.get("/equity")
    def account_equity(conn=Depends(get_conn)):
        """Your account's value day by day, from the positions you recorded (the hero on Today)."""
        return account_now(conn, store)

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
