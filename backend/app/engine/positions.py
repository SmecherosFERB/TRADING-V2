"""Open/closed position metrics (and, in later steps, SELL alerts)."""
from __future__ import annotations

from datetime import date

from app.engine.context import trading_days_until


def _d(x) -> date:
    return x if isinstance(x, date) else date.fromisoformat(str(x)[:10])


def position_metrics(pos: dict, last_close: float | None, today) -> dict:
    """R and P&L vs the position's own entry; 1R = entry − initial stop (a trailed stop does not change 1R)."""
    one_r = float(pos["entry"]) - float(pos["initial_stop"])
    closed = pos.get("status") == "closed" and pos.get("exit_price") is not None
    px = float(pos["exit_price"]) if closed else last_close
    end = _d(pos["closed_at"]) if closed and pos.get("closed_at") else _d(today)
    days = max(0, trading_days_until(_d(pos["opened_at"]), end, pos.get("market", "stocks")))
    if px is None:
        return {"r_now": None, "pnl_now": None, "days_held": days, "last": None}
    return {"r_now": round((px - float(pos["entry"])) / one_r, 4) if one_r > 0 else None,
            "pnl_now": round((px - float(pos["entry"])) * float(pos["qty"]), 2), "days_held": days, "last": px}


def positions_summary(closed: list[dict]) -> dict:
    rs, pnl = [], 0.0
    for p in closed:
        m = position_metrics(p, None, p.get("closed_at") or p["opened_at"])
        if m["r_now"] is not None:
            rs.append(m["r_now"])
        pnl += m["pnl_now"] or 0.0
    n = len(closed)
    return {"n": n, "win_rate": (sum(1 for r in rs if r > 0) / len(rs)) if rs else None,
            "avg_r": (sum(rs) / len(rs)) if rs else None, "total_pnl": round(pnl, 2)}
