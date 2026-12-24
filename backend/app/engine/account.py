"""The account's value over time, from the positions you recorded (for the hero on Today).

value(d) = money put in by d + profit of positions sold on or before d + open profit of positions held on d,
where open profit uses the last stored close on or before d (or the entry price while there is none).
"""
from __future__ import annotations

from datetime import date

import pandas as pd


def _d(x) -> date:
    return x if isinstance(x, date) else date.fromisoformat(str(x)[:10])


def _sign(p: dict) -> float:
    return -1.0 if p.get("direction") == "short" else 1.0


def account_curve(positions: list[dict], closes: dict[int, pd.Series], capital: float,
                  today: date | None = None, flows: list[tuple[date, float]] = ()) -> dict:
    """`closes` maps a position id to its daily closes (index: dates). Points are the days any price moved, or money did.
    `capital` is all the money put in; `flows` the part of it added (or, negative, taken out) after the start."""
    capital = float(capital)
    if not positions:
        return {"capital": capital, "value": capital, "change_day": 0.0, "change_day_pct": 0.0, "open_pnl": 0.0,
                "realized_pnl": 0.0, "total_pnl": 0.0, "total_pct": 0.0, "since": None, "points": [],
                "contributions": [], "start": capital, "added": 0.0}
    start = min(_d(p["opened_at"]) for p in positions)
    days: set[date] = {start}
    series: dict[int, pd.Series] = {}
    for p in positions:
        s = closes.get(p["id"])
        if s is not None and len(s):
            s = pd.Series(s.to_numpy(dtype=float), index=[_d(x) for x in s.index]).sort_index()
            series[p["id"]] = s
            days.update(x for x in s.index if x >= _d(p["opened_at"]))
        days.add(_d(p["opened_at"]))
        if p.get("status") == "closed" and p.get("closed_at"):
            days.add(_d(p["closed_at"]))
    if today is not None:
        days = {x for x in days if x <= today} or {start}
    later = [(d, a) for d, a in flows if d > start]        # before the first trade it is part of the start
    days.update(d for d, _ in later)
    begin = capital - sum(a for _, a in later)
    dates = sorted(days)

    def price_on(p: dict, d: date) -> float:
        s = series.get(p["id"])
        if s is None:
            return float(p["entry"])
        upto = s[s.index <= d]
        return float(upto.iloc[-1]) if len(upto) else float(p["entry"])

    def share(p: dict, d: date) -> float:
        """What this position adds to the account on day d: its profit if sold by then, else its open profit."""
        if _d(p["opened_at"]) > d:
            return 0.0
        sold = p.get("status") == "closed" and p.get("closed_at") and p.get("exit_price") is not None
        if sold and _d(p["closed_at"]) <= d:
            return _sign(p) * (float(p["exit_price"]) - float(p["entry"])) * float(p["qty"])
        return _sign(p) * (price_on(p, d) - float(p["entry"])) * float(p["qty"])

    def is_sold(p: dict, d: date) -> bool:
        return bool(p.get("status") == "closed" and p.get("closed_at") and p.get("exit_price") is not None
                    and _d(p["closed_at"]) <= d)

    paid = {d: sum(a for x, a in later if x == d) for d in dates}
    put_in, points, grown = begin, [], 1.0
    for d in dates:
        put_in += paid[d]
        before = (points[-1]["v"] if points else begin) + paid[d]
        points.append({"d": d.isoformat(), "v": round(put_in + sum(share(p, d) for p in positions), 2)})
        grown *= points[-1]["v"] / before if before > 0 else 1.0
    last = dates[-1]
    prev_day = dates[-2] if len(dates) > 1 else None
    last_real = sum(share(p, last) for p in positions if is_sold(p, last))
    last_open = sum(share(p, last) for p in positions if not is_sold(p, last))
    contributions = [{"id": p["id"], "symbol": p.get("symbol", ""), "market": p.get("market", "stocks"),
                      "status": "closed" if is_sold(p, last) else "open",
                      "day_change": round(share(p, last) - (share(p, prev_day) if prev_day else 0.0), 2),
                      "total": round(share(p, last), 2)}
                     for p in positions if _d(p["opened_at"]) <= last]
    contributions.sort(key=lambda x: (-abs(x["day_change"]), -abs(x["total"])))
    value = points[-1]["v"]
    prev = (points[-2]["v"] if len(points) > 1 else begin) + paid[last]
    change = round(value - prev, 2)
    total = round(value - capital, 2)
    return {"capital": capital, "value": value, "change_day": change,
            "change_day_pct": (change / prev * 100) if prev else 0.0,
            "open_pnl": round(last_open, 2), "realized_pnl": round(last_real, 2), "total_pnl": total,
            "total_pct": (grown - 1) * 100, "since": dates[0].isoformat(), "points": points,
            "contributions": contributions, "start": round(begin, 2), "added": round(capital - begin, 2)}
