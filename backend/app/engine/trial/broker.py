"""The Nasdaq strategy's trades sent to an Alpaca paper account (off by default), to measure the price really paid.

The strategy earns little per trade, so its real costs decide whether it works. Every minute the account is moved to what
the trial holds: whole shares, market orders, New York hours only. Alpaca doesn't let one order turn a long into a short,
so a turn closes first and opens after the fill.
"""
from __future__ import annotations

import logging
import time
import uuid
from datetime import datetime

from app.engine.trial import book

log = logging.getLogger(__name__)
MEMBER, SYMBOL = "intraday", "QQQ"
DEAD = ("canceled", "expired", "rejected", "done_for_day", "stopped", "suspended")
ERRORS_A_DAY = 5
DDL = """CREATE TABLE IF NOT EXISTS trial_orders(id TEXT PRIMARY KEY, day TEXT NOT NULL, side TEXT NOT NULL, qty REAL NOT NULL,
  decided REAL NOT NULL, sent_at TEXT NOT NULL, status TEXT NOT NULL, filled_qty REAL NOT NULL DEFAULT 0, price REAL, filled_at TEXT,
  error TEXT)"""


def _sign(side: str) -> int:
    return 1 if side == "buy" else -1


def held(conn) -> int:
    rows = conn.execute("SELECT side, filled_qty FROM trial_orders").fetchall()
    return round(sum(_sign(r["side"]) * r["filled_qty"] for r in rows))


def sync(conn, client) -> bool:
    """Read back the open orders. True when none is left open."""
    from app.alpaca import AlpacaError

    done = True
    for o in [dict(r) for r in conn.execute("SELECT * FROM trial_orders WHERE status = 'open'")]:
        try:
            got = client.order_by_client_id(o["id"])
        except AlpacaError as e:
            if e.status == 404:                    # the request never arrived
                conn.execute("UPDATE trial_orders SET status = 'error', error = 'not received' WHERE id = ?", (o["id"],))
                continue
            raise
        ended = got.get("status") == "filled" or got.get("status") in DEAD
        done &= ended
        price = got.get("filled_avg_price")
        conn.execute("UPDATE trial_orders SET status = ?, filled_qty = ?, price = ?, filled_at = ? WHERE id = ?",
                     (got["status"] if ended else "open", float(got.get("filled_qty") or 0), float(price) if price else None,
                      got.get("filled_at"), o["id"]))
    conn.commit()
    return done


def follow(conn, client, now: datetime, day: str, wait: float = 1.5) -> None:
    """Move the paper account to what the trial holds now."""
    from app.alpaca import AlpacaError

    conn.execute(DDL)
    for _ in range(2):                             # a turn from long to short takes two orders
        if not sync(conn, client):
            return
        want, have = int(book.units(conn, MEMBER).get(SYMBOL, 0.0)), held(conn)
        if want * have < 0:
            want = 0
        if want == have:
            return
        errors = conn.execute("SELECT COUNT(*) FROM trial_orders WHERE day = ? AND status IN ('error', 'rejected')", (day,)).fetchone()[0]
        if errors >= ERRORS_A_DAY:
            return
        last = [f for f in book.fills(conn, MEMBER)][-1]
        o = {"symbol": SYMBOL, "qty": str(abs(want - have)), "side": "buy" if want > have else "sell", "type": "market",
             "time_in_force": "day", "client_order_id": f"tv2-trial-{uuid.uuid4().hex}"}
        conn.execute("INSERT INTO trial_orders(id, day, side, qty, decided, sent_at, status) VALUES (?,?,?,?,?,?,'open')",
                     (o["client_order_id"], day, o["side"], abs(want - have), last["price"], now.isoformat()))
        conn.commit()                              # written down first: a lost reply is looked up, never sent twice
        try:
            client.submit(o)
        except AlpacaError as e:
            conn.execute("UPDATE trial_orders SET status = 'error', error = ? WHERE id = ?", (e.message, o["client_order_id"]))
            conn.commit()
            log.warning("live trial: Alpaca refused %s %s %s: %s", o["side"], o["qty"], SYMBOL, e.message)
            return
        time.sleep(wait)


def report(conn, on: bool) -> dict:
    """What the fills cost next to the price decided on, in percent of the money traded."""
    conn.execute(DDL)
    rows = [dict(r) for r in conn.execute("SELECT * FROM trial_orders ORDER BY sent_at")]
    filled = [r for r in rows if r["price"] and r["filled_qty"]]
    traded = sum(r["filled_qty"] * r["decided"] for r in filled)
    paid = sum(_sign(r["side"]) * (r["price"] - r["decided"]) * r["filled_qty"] for r in filled)
    failed = next((r["error"] for r in reversed(rows) if r["error"]), None) if rows and rows[-1]["status"] == "error" else None
    return {"on": on, "trades": len(filled), "slippage": paid / traded if traded else None, "error": failed}
