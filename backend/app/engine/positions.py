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


def _fmt(d: date) -> str:
    return f"{d.strftime('%b')} {d.day}"


def price_alerts(pos: dict, bars, max_bars: int) -> list[dict]:
    """Stop hit, target reached and time limit, from the bars after the opening day (the opening day's range
    includes prices from before the entry)."""
    if bars is None or len(bars) == 0:
        return []
    after = bars[bars.index > str(pos["opened_at"])[:10]]
    out = []
    stop, target = float(pos["stop"]), pos.get("target")
    since = max(str(pos["opened_at"])[:10], str(pos.get("stop_changed_at") or "")[:10])
    window = after[after.index > since]
    hit = window[window["low"] <= stop]
    if len(hit):
        d = hit.index[0].date()
        out.append({"kind": "stop_hit", "key": f"{d.isoformat()} @ {stop}", "level": "sell",
                    "text": f"SELL — stop hit (low {hit['low'].iloc[0]:.2f} on {_fmt(d)}, stop {stop:.2f})"})
    if target is not None:
        reached = after[after["high"] >= float(target)]
        if len(reached):
            d = reached.index[0].date()
            out.append({"kind": "target_hit", "key": d.isoformat(), "level": "sell",
                        "text": f"SELL — target reached (high {reached['high'].iloc[0]:.2f} on {_fmt(d)}, "
                                f"target {float(target):.2f})"})
    if len(after) >= max_bars:
        d = after.index[max_bars - 1].date()
        out.append({"kind": "time_limit", "key": d.isoformat(), "level": "sell",
                    "text": f"SELL — {max_bars}-day time limit reached on {_fmt(d)} (the historical odds assume an "
                            "exit here)"})
    return out


def news_alerts(pos: dict, filings: list | None, news: list | None, earnings: date | None, session: date) -> list[dict]:
    from app.config import get_param
    from app.engine.context import _about, classify_filings, tag_headline
    from app.models import Candidate

    opened = _d(pos["opened_at"])
    out: list[dict] = []
    if filings:
        f = classify_filings(filings, session)["offering"]
        if f and _d(f["filed"]) >= opened:
            out.append({"kind": "offering", "key": f"{f['form']} {f['filed']}", "level": "sell",
                        "text": f"SELL — share offering filed {_fmt(_d(f['filed']))} ({f['form']})"})
    if news:
        veto = get_param("news.veto")[pos["market"]]
        probe = Candidate(pos["symbol"], pos["market"], "", session, "buy_stop", 0, 0, 0, 0, {}, 0)
        for n in news:
            tags = [t for t in tag_headline(n["title"], pos["market"]) if t in veto]
            if tags and _d(n["published"]) >= opened and _about(n["title"], probe):
                out.append({"kind": "bad_news", "key": n["title"][:200], "level": "review",
                            "text": f'Review — news: {tags[0]} — "{n["title"]}"'})
    if earnings is not None and pos["market"] == "stocks":
        n = trading_days_until(session, earnings, "stocks")
        if 0 <= n <= 2:
            when = "today" if n == 0 else f"in {n} trading day{'s' if n != 1 else ''}"
            out.append({"kind": "earnings", "key": earnings.isoformat(), "level": "review",
                        "text": f"Consider selling or tightening the stop — earnings {when} (gap risk)"})
    return out
