"""Every trade you recorded, at the prices you entered, and the profit of each year: for your own books.

Profit of a sale = what it brought, less the average price of what you held. Dividends, interest and the broker's fees aren't here: the
app doesn't know them. How a country taxes this, and with which method, is not decided here either: the file has every trade.
"""
from __future__ import annotations

import csv
import io

from app import db
from app.engine import mybook

COLUMNS = ["date", "symbol", "market", "bought_for", "side", "units", "price_usd", "amount_usd", "profit_usd"]


def lines(conn) -> list[dict]:
    """Oldest first; `profit` only on what ends a holding or a part of it."""
    rows = mybook.trades(conn)
    profit, out = mybook.realised(rows, as_paid=True), []

    def add(on, symbol, market, source, side, units, price, gain=None):
        out.append({"on": on, "symbol": symbol, "market": market, "source": source, "side": side, "units": round(units, 8), "price": price,
                    "amount": round(units * price, 2), "profit": None if gain is None else round(gain, 2)})

    for t in rows:
        add(t["traded_on"], t["symbol"], t["market"], mybook.NAMES[t["key"]], "buy" if t["qty"] > 0 else "sell", abs(t["paid_qty"]),
            t["paid_price"], profit.get(t["id"]))
    for p in db.list_positions(conn):
        short, cost = p["direction"] == "short", p["paid_price"] * p["paid_qty"]
        add(p["opened_at"], p["symbol"], p["market"], "Signal", "sell short" if short else "buy", p["paid_qty"], p["paid_price"])
        if p["status"] == "closed" and p["exit_price"] is not None:
            gain = p["exit_price"] * p["qty"] - cost
            add(p["closed_at"], p["symbol"], p["market"], "Signal", "buy back" if short else "sell", p["qty"], p["exit_price"], -gain if short else gain)
    return sorted(out, key=lambda x: x["on"])


def by_year(trades: list[dict]) -> list[dict]:
    """Newest first: the profit of what was sold in each year, funds and stocks apart from coins."""
    out: dict[int, dict] = {}
    for t in trades:
        y = out.setdefault(int(t["on"][:4]), {"year": int(t["on"][:4]), "trades": 0, "stocks": 0.0, "crypto": 0.0})
        y["trades"] += 1
        y["crypto" if t["market"] == "crypto" else "stocks"] += t["profit"] or 0.0
    return [y | {"stocks": round(y["stocks"], 2), "crypto": round(y["crypto"], 2)} for _, y in sorted(out.items(), reverse=True)]


def as_csv(trades: list[dict]) -> str:
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(COLUMNS)
    for t in trades:
        w.writerow([t["on"], t["symbol"], t["market"], t["source"], t["side"], t["units"], t["price"], t["amount"], "" if t["profit"] is None else t["profit"]])
    return buf.getvalue()
