"""Money you put into the account or took out. It is never profit or loss: the curve steps, the return doesn't.

The capital setting is always all the money put in, less what was taken out; a payment changes it together with its row here.
"""
from __future__ import annotations

from datetime import UTC, date, datetime

import pandas as pd

from app import db

DDL = """CREATE TABLE IF NOT EXISTS account_money(id INTEGER PRIMARY KEY AUTOINCREMENT, day TEXT NOT NULL, amount REAL NOT NULL,
  created_at TEXT NOT NULL)"""
LATE_PLAN = 7                        # days: an account much older than the plan's record can't be compared with it
OLDEST_SPY = 7                       # days: older prices would compare your value today with SPY's of last week


def rows(conn) -> list[dict]:
    """Newest first."""
    conn.execute(DDL)
    return [dict(r) for r in conn.execute("SELECT id, day AS 'on', amount FROM account_money ORDER BY day DESC, id DESC")]


def since_last_trades(conn) -> float:
    """Money entered after you last confirmed trades: it waits for the next weekly check."""
    from app.engine import mybook

    last = max((t["batch"] for t in mybook.trades(conn)), default=None)
    conn.execute(DDL)
    return 0.0 if last is None else float(conn.execute("SELECT COALESCE(SUM(amount), 0) FROM account_money WHERE created_at > ?", (last,)).fetchone()[0])


def _capital_after(conn, by: float) -> float:
    capital = round(float(db.get_settings(conn)["capital"]) + by, 2)
    if capital <= 0:
        raise ValueError("That is more than you put in, and the app sizes trades on the money put in. Enter a smaller amount.")
    return capital


def add(conn, on: date, amount: float) -> float:
    """Returns the capital after it. The payment and the capital are saved together, or neither is."""
    conn.execute(DDL)
    capital = _capital_after(conn, amount)
    with conn:
        conn.execute("INSERT INTO account_money(day, amount, created_at) VALUES (?,?,?)", (on.isoformat(), amount, datetime.now(UTC).isoformat()))
        db.put_settings(conn, {"capital": capital})
    return capital


def remove(conn, money_id: int) -> float | None:
    """A payment entered by mistake. The capital after it, or None when there is no such row."""
    conn.execute(DDL)
    r = conn.execute("SELECT amount FROM account_money WHERE id = ?", (money_id,)).fetchone()
    if r is None:
        return None
    capital = _capital_after(conn, -r["amount"])
    with conn:
        conn.execute("DELETE FROM account_money WHERE id = ?", (money_id,))
        db.put_settings(conn, {"capital": capital})
    return capital


def in_currency(currency: str, value: float, return_pct: float, since: date | None, start: float, paid: list[tuple[date, float]], rate: pd.Series | None) -> dict | None:
    """The account in the money you live on. `rate`: units of it for a dollar. Each payment counts at the rate of its own day."""
    if rate is None or rate.empty:
        return None
    now = float(rate.iloc[-1])
    out = {"currency": currency, "rate": round(now, 4), "rate_on": rate.index[-1].isoformat(), "value": round(value * now, 2)}
    if since is None or rate.index[0] > since:
        return out

    def on(d: date) -> float:
        return float(rate[rate.index <= d].iloc[-1])

    put_in = start * on(since) + sum(amount * on(max(d, since)) for d, amount in paid)
    dollar = now / on(since) - 1
    return out | {"profit": round(value * now - put_in, 2), "return_pct": ((1 + return_pct / 100) * (1 + dollar) - 1) * 100, "dollar_pct": dollar * 100}


def in_plan(points: list[dict], start: float, paid: list[tuple[date, float]], plan: pd.Series) -> dict | None:
    """The same money on the same days, had it followed the portfolios' own record. It grows from the close of the day you paid it in."""
    if not points or plan.empty:
        return None
    first, last = (date.fromisoformat(points[k]["d"]) for k in (0, -1))
    plan = plan.set_axis(plan.index.date)
    if (plan.index[0] - first).days > LATE_PLAN or (last - plan.index[-1]).days > OLDEST_SPY:
        return None

    def level(d: date) -> float:
        s = plan[plan.index <= d]
        return float(s.iloc[-1]) if len(s) else 1.0

    now = level(last)
    value = start * now / level(first) + sum(amount * now / level(max(d, first)) for d, amount in paid)
    return {"value": round(value, 2), "return_pct": (now / level(first) - 1) * 100}


def in_spy(points: list[dict], start: float, paid: list[tuple[date, float]], spy: pd.Series | None, opens: pd.Series | None = None) -> dict | None:
    """The same money on the same days in SPY, dividends included. Every payment buys (or sells) halfway between the open and the
    close of its day, as nobody knows the minute you traded; on a day without a price yet, at the close before."""
    if not points or spy is None or spy.empty:
        return None
    days = [date.fromisoformat(p["d"]) for p in points]
    if spy.index[0] >= days[0] or (days[-1] - spy.index[-1]).days > OLDEST_SPY:
        return None

    def close(d: date) -> float:
        return float(spy[spy.index <= d].iloc[-1])

    def bought(d: date) -> float:
        if d in spy.index and opens is not None and opens.get(d, 0) > 0:
            return (float(opens[d]) + float(spy[d])) / 2
        return float(spy[spy.index < d].iloc[-1])

    first = bought(days[0])
    units = start / first
    left, out = sorted(paid), []
    for d in days:
        while left and left[0][0] <= d:
            on, amount = left.pop(0)
            units += amount / (bought(on) if on > days[0] else first)
        out.append(round(units * close(d), 2))
    return {"points": out, "value": out[-1], "return_pct": (close(days[-1]) / first - 1) * 100}
