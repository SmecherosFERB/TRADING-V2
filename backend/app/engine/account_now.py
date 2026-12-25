"""Your account as it is now: every position and portfolio trade you recorded, valued at the stored closes, next to SPY."""
from __future__ import annotations

from datetime import UTC, date, datetime, timedelta

import pandas as pd

from app import db
from app.config import get_param
from app.engine import money, mybook
from app.engine.account import account_curve
from app.engine.actions import open_risk
from app.engine.portfolio_track import plan_curve
from app.providers import fx
from app.store import BarStore


def account_now(conn, store: BarStore) -> dict:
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
    dated = None if spy is None else spy.set_axis(spy.index.date)
    out["spy"] = money.in_spy(out["points"], out["start"], [f for f in paid if since and f[0] > since],
                              None if dated is None else dated["close"].dropna(), None if dated is None else dated["open"])
    out["plan"] = money.in_plan(out["points"], out["start"], [f for f in paid if since and f[0] > since], plan_curve(conn, store)) if len(out["points"]) > 1 else None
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


def last_week(d: dict) -> dict | None:
    """What the last seven days of prices did to the account and to SPY, in %. Money added or taken out is left out of it."""
    points = d["points"]
    if len(points) < 2 or not d["spy"]:
        return None
    end = date.fromisoformat(points[-1]["d"])
    i = max((k for k, p in enumerate(points) if date.fromisoformat(p["d"]) <= end - timedelta(days=7)), default=0)
    first = points[i]
    paid = sum(m["amount"] for m in d["money"] if first["d"] < m["on"] <= points[-1]["d"])
    spy, before = d["spy"]["points"], first["v"] + paid
    if before <= 0 or spy[i] + paid <= 0:
        return None
    return {"from": first["d"], "to": points[-1]["d"], "account": (points[-1]["v"] / before - 1) * 100, "spy": (spy[-1] / (spy[i] + paid) - 1) * 100}
