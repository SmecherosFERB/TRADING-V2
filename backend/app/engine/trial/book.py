"""The trial's paper book: every fill as it happened, one value per member and day. Nothing is ever rewritten."""
from __future__ import annotations

import json
from datetime import date, datetime

import pandas as pd

START = 10_000.0                  # each member's own paper account; results are shown in percent
DDL = """
CREATE TABLE IF NOT EXISTS trial_fills(id INTEGER PRIMARY KEY, at TEXT NOT NULL, day TEXT NOT NULL, member TEXT NOT NULL,
  symbol TEXT NOT NULL, units REAL NOT NULL, price REAL NOT NULL, cost REAL NOT NULL, reason TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS trial_days(day TEXT NOT NULL, member TEXT NOT NULL, equity REAL NOT NULL, interest REAL NOT NULL,
  marks TEXT NOT NULL, PRIMARY KEY(day, member));
CREATE TABLE IF NOT EXISTS trial_slots(day TEXT NOT NULL, slot TEXT NOT NULL, at TEXT NOT NULL, status TEXT NOT NULL,
  note TEXT NOT NULL, PRIMARY KEY(day, slot));
CREATE TABLE IF NOT EXISTS trial_splits(id INTEGER PRIMARY KEY, day TEXT NOT NULL, symbol TEXT NOT NULL, factor REAL NOT NULL,
  fill_id INTEGER NOT NULL);
"""


def ready(conn) -> None:
    conn.executescript(DDL)


def fills(conn, member: str | None = None) -> list[dict]:
    q = "SELECT * FROM trial_fills" + (" WHERE member = ?" if member else "") + " ORDER BY id"
    return [dict(r) for r in conn.execute(q, (member,) if member else ())]


def units(conn, member: str, before: date | None = None) -> dict[str, float]:
    """What a member holds now, or held going into a day; a split multiplies the units bought before it."""
    out: dict[str, float] = {}
    splits = [dict(r) for r in conn.execute("SELECT * FROM trial_splits ORDER BY id")]
    for f in fills(conn, member):
        if before is not None and f["day"] >= before.isoformat():
            continue
        n = f["units"]
        for s in splits:
            if s["symbol"] == f["symbol"] and f["id"] <= s["fill_id"]:
                n *= s["factor"]
        out[f["symbol"]] = out.get(f["symbol"], 0.0) + n
    return {s: n for s, n in out.items() if abs(n) > 1e-9}


def cash(conn, member: str) -> float:
    paid = sum(f["units"] * f["price"] + f["cost"] for f in fills(conn, member))
    interest = conn.execute("SELECT COALESCE(SUM(interest), 0) FROM trial_days WHERE member = ?", (member,)).fetchone()[0]
    return START - paid + interest


def equity(conn, member: str, prices: dict[str, float]) -> float:
    return cash(conn, member) + sum(n * prices[s] for s, n in units(conn, member).items())


def last_value(conn, member: str) -> float:
    """What the member was worth at the last close."""
    r = conn.execute("SELECT equity FROM trial_days WHERE member = ? ORDER BY day DESC LIMIT 1", (member,)).fetchone()
    return float(r[0]) if r else START


def trade(conn, now: datetime, day: date, member: str, symbol: str, n: float, price: float, rate: float, reason: str) -> None:
    if abs(n) * price < 0.01:
        return
    conn.execute("INSERT INTO trial_fills(at, day, member, symbol, units, price, cost, reason) VALUES (?,?,?,?,?,?,?,?)",
                 (now.isoformat(), day.isoformat(), member, symbol, n, price, abs(n) * price * rate, reason))


def split(conn, day: date, symbol: str, factor: float) -> None:
    last = conn.execute("SELECT COALESCE(MAX(id), 0) FROM trial_fills").fetchone()[0]
    conn.execute("INSERT INTO trial_splits(day, symbol, factor, fill_id) VALUES (?,?,?,?)", (day.isoformat(), symbol, factor, last))


def slot_done(conn, day: date, slot: str) -> bool:
    return conn.execute("SELECT 1 FROM trial_slots WHERE day = ? AND slot = ?", (day.isoformat(), slot)).fetchone() is not None


def finish(conn, now: datetime, day: date, slot: str, status: str, note: dict) -> None:
    conn.execute("INSERT OR IGNORE INTO trial_slots(day, slot, at, status, note) VALUES (?,?,?,?,?)",
                 (day.isoformat(), slot, now.isoformat(), status, json.dumps(note)))
    conn.commit()


def mark(conn, day: date, member: str, prices: dict[str, float], bill: float, borrow: float, dividends: float = 0.0) -> None:
    """Close the day: interest on the cash, the fee for what is sold short, dividends received (or owed on a short),
    and the value at the close."""
    held = {s: n * prices[s] for s, n in units(conn, member).items()}
    short = -sum(v for v in held.values() if v < 0)
    money = cash(conn, member)
    interest = max(money, 0.0) * bill - short * borrow / 252 + dividends
    conn.execute("INSERT OR IGNORE INTO trial_days(day, member, equity, interest, marks) VALUES (?,?,?,?,?)",
                 (day.isoformat(), member, money + interest + sum(held.values()), interest,
                  json.dumps({s: prices[s] for s in held})))


def values(conn) -> pd.DataFrame:
    """Value of every member at every close, starting from the account it began with."""
    rows = conn.execute("SELECT day, member, equity FROM trial_days ORDER BY day").fetchall()
    d = pd.DataFrame([dict(r) for r in rows], columns=["day", "member", "equity"])
    return d.pivot(index="day", columns="member", values="equity")
