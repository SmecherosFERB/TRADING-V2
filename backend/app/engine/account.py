"""The account's value over time, from the positions you recorded (for the hero on Today).

value(d) = capital + profit of positions sold on or before d + open profit of positions held on d,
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
                  today: date | None = None) -> dict:
    """`closes` maps a position id to its daily closes (index: dates). Points are the days any price moved."""
    capital = float(capital)
    if not positions:
        return {"capital": capital, "value": capital, "change_day": 0.0, "change_day_pct": 0.0, "open_pnl": 0.0,
                "realized_pnl": 0.0, "total_pnl": 0.0, "total_pct": 0.0, "since": None, "points": []}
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
    dates = sorted(days)

    def price_on(p: dict, d: date) -> float:
        s = series.get(p["id"])
        if s is None:
            return float(p["entry"])
        upto = s[s.index <= d]
        return float(upto.iloc[-1]) if len(upto) else float(p["entry"])

    def realised(p: dict) -> float:
        return _sign(p) * (float(p["exit_price"]) - float(p["entry"])) * float(p["qty"])

    points, last_open, last_real = [], 0.0, 0.0
    for d in dates:
        real = open_ = 0.0
        for p in positions:
            if _d(p["opened_at"]) > d:
                continue
            sold = p.get("status") == "closed" and p.get("closed_at") and p.get("exit_price") is not None
            if sold and _d(p["closed_at"]) <= d:
                real += realised(p)
            else:
                open_ += _sign(p) * (price_on(p, d) - float(p["entry"])) * float(p["qty"])
        points.append({"d": d.isoformat(), "v": round(capital + real + open_, 2)})
        last_open, last_real = open_, real
    value = points[-1]["v"]
    prev = points[-2]["v"] if len(points) > 1 else capital
    change = round(value - prev, 2)
    total = round(value - capital, 2)
    return {"capital": capital, "value": value, "change_day": change,
            "change_day_pct": (change / prev * 100) if prev else 0.0,
            "open_pnl": round(last_open, 2), "realized_pnl": round(last_real, 2), "total_pnl": total,
            "total_pct": (total / capital * 100) if capital else 0.0, "since": dates[0].isoformat(), "points": points}
