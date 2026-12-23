"""What the trial has done so far: the members held together, next to SPY, and what the page shows of it."""
from __future__ import annotations

import json
import math
from datetime import date, datetime

import numpy as np
import pandas as pd

from app.config import get_param
from app.engine.setups.base import clean
from app.engine.trial import book, broker
from app.engine.trial.engine import BOND, CALM, INDEX, MEMBERS, STOCK, hours, slots
from app.engine.trial.feed import COINS
from app.engine.trial.flows import month_place
from app.store import NY, BarStore

SHARES = {"coins": 0.178, "intraday": 0.238, "flows": 0.529, "calm": 0.055}     # the backtest's last month (2026-03)
LOOKBACK, MOVE, MONTHS, ENOUGH = 126, 0.0002, 12, 60
NAMES = {
    "intraday": ("Nasdaq intraday", "Every half hour: buys QQQ when it leaves its usual range upwards, sells it short when it leaves downwards. Never overnight."),
    "flows": ("Fund rebalancing", "Balanced funds must sell stocks after stocks beat bonds, and buy after a fall. Ten minutes before the close it stands on their side of the trade: SPY against IEF."),
    "calm": ("Calm markets", "Earns the price of crash insurance (SVXY) while the VIX is below its 3-month level; out when fear takes over."),
    "coins": ("Bitcoin and Ethereum trend", "Holds more of each coin the more of nine trend measures point up, and less when it is wild."),
}
# Sharpe above T-bills: until 2023-12, since then (to 2026-03); from scripts/bundle_lab.py, 2026-12-23
BACKTEST = {"from": "2007-06", "to": "2026-03", "a_year": 0.103, "recent_a_year": 0.101, "older": 1.49, "recent": 1.05, "max_drawdown": -0.105,
            "unseen": {"from": "2026-04", "days": 168, "return": 0.038, "sharpe": 0.47, "intraday_return": 0.089, "intraday_sharpe": 1.21, "spy_return": 0.133},
            "members": {"intraday": {"older": 1.60, "recent": 0.95}, "flows": {"older": 0.83, "recent": 0.30},
                        "calm": {"older": 0.51, "recent": -0.06}, "coins": {"older": 1.24, "recent": 0.36}}}


def together(values: pd.DataFrame) -> tuple[pd.Series, dict[str, float]]:
    """Value of the members held together (1 at the start) and the share each has now. The shares are set at each
    month's first close, from the live volatility once there are 126 days of it."""
    r = pd.concat([pd.DataFrame([dict.fromkeys(values.columns, book.START)]), values]).pct_change().iloc[1:].fillna(0.0)
    first = month_place(pd.DatetimeIndex(values.index))[1].to_numpy() == 1
    w = np.array([SHARES[m] for m in values.columns])
    value, out = 1.0, []
    for i, day in enumerate(r.to_numpy()):
        gain = float(w @ day)
        value *= 1 + gain
        w = w * (1 + day) / (1 + gain)
        if first[i] and i + 1 >= LOOKBACK:
            inv = 1 / r.iloc[i + 1 - LOOKBACK:i + 1].std().clip(lower=1e-6).to_numpy()
            new = inv / inv.sum()
            value *= 1 - np.abs(new - w).sum() * MOVE
            w = new
        out.append(value)
    return pd.Series(out, values.index, dtype=float), dict(zip(values.columns, w.round(4).tolist(), strict=True))


def _spy(store: BarStore, days: list[str]) -> list[float] | None:
    b = store.load("stocks", "SPY")
    if b is None or not days:
        return None
    c = clean(b)["close"]
    c.index = c.index.strftime("%Y-%m-%d")
    before = c[c.index < days[0]]
    if before.empty:
        return None
    return (c.reindex(days).ffill() / before.iloc[-1]).fillna(1.0).round(5).tolist()


def _months_later(d: date, n: int) -> date:
    y, m = divmod(d.month - 1 + n, 12)
    return date(d.year + y, m + 1, min(d.day, 28))


def _clock(now: datetime) -> dict:
    ny = now.astimezone(NY)
    h, minute = hours(ny.date()), ny.hour * 60 + ny.minute
    if h is None or minute >= h[1]:
        return {"open": False, "next": None}
    ahead = [(m, n) for m, n in slots(h[1]) if m > minute]
    at = ny.replace(hour=ahead[0][0] // 60, minute=ahead[0][0] % 60, second=0, microsecond=0).isoformat() if ahead else None
    return {"open": minute >= h[0], "next": at}


def summary(conn, store: BarStore, now: datetime, live: dict[str, float]) -> dict:
    """Everything the page needs. `live`: symbol → price now, for what is held."""
    book.ready(conn)
    values, all_fills = book.values(conn), book.fills(conn)
    total, shares = together(values) if len(values) else (pd.Series(dtype=float), SHARES)
    row = conn.execute("SELECT day FROM trial_slots ORDER BY at LIMIT 1").fetchone()
    began = row[0] if row else None
    members = []
    for m in MEMBERS:
        mine = [f for f in all_fills if f["member"] == m]
        held = book.units(conn, m)
        known = {**{f["symbol"]: f["price"] for f in mine}, **{s: p for s, p in live.items() if p}}
        value = book.equity(conn, m, known)
        last = conn.execute("SELECT day, at, status, note FROM trial_slots WHERE slot LIKE ? AND status = 'done' ORDER BY at DESC LIMIT 1",
                            (f"{m}%",)).fetchone()
        closed = values[m].iloc[-1] if m in values and len(values) else book.START
        members.append({
            "id": m, "name": NAMES[m][0], "what": NAMES[m][1], "share": shares.get(m, SHARES[m]), "return": value / book.START - 1,
            "today": value / float(closed) - 1,
            "holdings": [{"symbol": s, "share": n * known[s] / value, "price": known[s]} for s, n in sorted(held.items())],
            "last": {"day": last["day"], "at": last["at"], **json.loads(last["note"])} if last else None,
            "trades": len(mine), "backtest": BACKTEST["members"][m]})
    days = [str(d) for d in values.index]
    stats = None
    if len(total):
        r = pd.concat([pd.Series([1.0]), total]).pct_change().iloc[1:]
        bill = values_interest(conn, len(days))
        ex = r.to_numpy() - bill
        stats = {"return": float(total.iloc[-1] - 1), "max_drawdown": float((total / total.cummax().clip(lower=1.0) - 1).min()),
                 "sharpe": float(ex.mean() / ex.std(ddof=1) * math.sqrt(252)) if len(days) >= ENOUGH and ex.std(ddof=1) > 0 else None}
    missed = conn.execute("SELECT COUNT(*) FROM trial_slots WHERE status = 'missed'").fetchone()[0]
    done = conn.execute("SELECT COUNT(*) FROM trial_slots WHERE status = 'done' AND slot NOT IN ('start', 'splits', 'flat')").fetchone()[0]
    return {"started_on": began, "judged_on": _months_later(date.fromisoformat(began), MONTHS).isoformat() if began else None,
            "days": len(days), "clock": _clock(now), "members": members, "stats": stats, "backtest": BACKTEST,
            "curve": {"dates": days, "trial": total.round(5).tolist(), "spy": _spy(store, days)},
            "decisions": {"done": done, "missed": missed}, "alpaca": broker.report(conn, bool(get_param("alpaca.enabled") and get_param("alpaca.trial"))),
            "trades": [{**{k: f[k] for k in ("id", "at", "symbol", "units", "price", "reason")}, "member": NAMES[f["member"]][0],
                        "amount": f["units"] * f["price"]} for f in reversed(all_fills[-60:])]}


def values_interest(conn, n: int) -> float:
    """Average T-bill return of a day over the trial (what the intraday member's untouched cash earned)."""
    paid = conn.execute("SELECT COALESCE(SUM(interest / (equity - interest)), 0) FROM trial_days WHERE member = 'intraday'").fetchone()[0]
    return paid / n if n else 0.0


SYMBOLS = [("stocks", s) for s in (INDEX, STOCK, BOND, CALM)] + [("crypto", s) for s in COINS]
