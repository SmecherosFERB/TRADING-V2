"""Open/closed position metrics (and, in later steps, SELL alerts)."""
from __future__ import annotations

from datetime import date

from app.engine.context import trading_days_until


def _d(x) -> date:
    return x if isinstance(x, date) else date.fromisoformat(str(x)[:10])


def position_metrics(pos: dict, last_close: float | None, today) -> dict:
    """R and P&L vs the position's own entry; 1R = entry − initial stop (a trailed stop does not change 1R)."""
    sgn = -1.0 if pos.get("direction") == "short" else 1.0
    one_r = sgn * (float(pos["entry"]) - float(pos["initial_stop"]))
    closed = pos.get("status") == "closed" and pos.get("exit_price") is not None
    px = float(pos["exit_price"]) if closed else last_close
    end = _d(pos["closed_at"]) if closed and pos.get("closed_at") else _d(today)
    days = max(0, trading_days_until(_d(pos["opened_at"]), end, pos.get("market", "stocks")))
    if px is None:
        return {"r_now": None, "pnl_now": None, "days_held": days, "last": None}
    move = sgn * (px - float(pos["entry"]))
    return {"r_now": round(move / one_r, 4) if one_r > 0 else None,
            "pnl_now": round(move * float(pos["qty"]), 2), "days_held": days, "last": px}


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


def _px(x: float) -> str:
    from app.export import fmt_px

    return fmt_px(float(x))


def price_alerts(pos: dict, bars, max_bars: int) -> list[dict]:
    """See _price_alerts; read under the position's own strategy (its trailing limits)."""
    from app.config import strategy_scope

    with strategy_scope(pos.get("setup")):
        return _price_alerts(pos, bars, max_bars)


def _price_alerts(pos: dict, bars, max_bars: int) -> list[dict]:
    """SELL (or COVER, for shorts) alerts from the bars after the opening day, following the position's exit rule:
    stop hit, target (fixed) or half at the target (partial_trail), trailing exits (close through EMA20, chandelier
    stop) and the time limit (`max_bars` for fixed, plan.trail_max_bars for trailing rules). A moved stop is only
    checked on bars after the change."""
    from app.config import get_param
    from app.indicators import atr, ema

    if bars is None or len(bars) == 0:
        return []
    short = pos.get("direction") == "short"
    mode = pos.get("exit_mode") or "fixed"
    act = "COVER" if short else "SELL"
    sgn = -1.0 if short else 1.0
    opened = str(pos["opened_at"])[:10]
    after = bars[bars.index > opened]
    out: list[dict] = []
    entry, stop, target = float(pos["entry"]), float(pos["stop"]), pos.get("target")
    since = max(opened, str(pos.get("stop_changed_at") or "")[:10])
    window = after[after.index > since]
    adverse = window[window["high"] >= stop] if short else window[window["low"] <= stop]
    if len(adverse):
        d = adverse.index[0].date()
        px = adverse["high" if short else "low"].iloc[0]
        out.append({"kind": "stop_hit", "key": f"{d.isoformat()} @ {stop}", "level": "sell",
                    "text": f"{act} — stop hit ({'high' if short else 'low'} {_px(px)} on {_fmt(d)}, stop {_px(stop)})"})
    half_day = None
    if target is not None and mode in ("fixed", "partial_trail"):
        t = float(target)
        reached = after[after["low"] <= t] if short else after[after["high"] >= t]
        if len(reached):
            d = reached.index[0].date()
            px = reached["low" if short else "high"].iloc[0]
            if mode == "fixed":
                out.append({"kind": "target_hit", "key": d.isoformat(), "level": "sell",
                            "text": f"{act} — target reached ({'low' if short else 'high'} {_px(px)} on {_fmt(d)}, "
                                    f"target {_px(t)})"})
            else:
                half_day = reached.index[0]
                out.append({"kind": "half_target", "key": d.isoformat(), "level": "sell",
                            "text": f"{act} HALF — target {_px(t)} reached on {_fmt(d)}; move the stop on the rest to "
                                    f"the entry ({_px(entry)})"})
    if mode in ("partial_trail", "trail_ema20"):
        e20 = ema(bars["close"], 20)
        start = half_day if mode == "partial_trail" else None
        if mode == "trail_ema20" or start is not None:
            span = after[after.index >= start] if start is not None else after  # the rest can go on the half-fill bar
            through = span[sgn * (span["close"] - e20.reindex(span.index)) < 0]
            if len(through):
                d = through.index[0].date()
                out.append({"kind": "trail_exit", "key": d.isoformat(), "level": "sell",
                            "text": f"{act} {'the rest' if mode == 'partial_trail' else ''} — close "
                                    f"{_px(through['close'].iloc[0])} {'above' if short else 'below'} EMA20 on {_fmt(d)} "
                                    "(trailing exit)".replace("  ", " ")})
    if mode == "chandelier" and len(after):
        # As the simulator: highest high since the opening day (inclusive), starting from the initial stop, so
        # editing the stop never moves (or duplicates) the trailing exit.
        a = atr(bars)
        k = get_param("plan.chandelier_atr", pos.get("market"))
        span = bars[bars.index >= opened]
        first = float(pos.get("initial_stop") or stop)
        level = first
        for idx in range(1, len(span)):
            prev = span.iloc[:idx]
            ext = (prev["low"].min() + k * a.loc[prev.index[-1]]) if short else (prev["high"].max() - k * a.loc[prev.index[-1]])
            if ext == ext:
                level = min(level, ext) if short else max(level, ext)
            bar = span.iloc[idx]
            if level != first and ((short and bar["high"] >= level) or (not short and bar["low"] <= level)):
                d = span.index[idx].date()
                out.append({"kind": "trail_exit", "key": d.isoformat(), "level": "sell",
                            "text": f"{act} — trailing stop {_px(level)} hit on {_fmt(d)}"})
                break
    limit = max_bars if mode == "fixed" else get_param("plan.trail_max_bars", pos.get("market"))
    if len(after) >= limit:
        d = after.index[limit - 1].date()
        out.append({"kind": "time_limit", "key": d.isoformat(), "level": "sell",
                    "text": f"{act} — {limit}-day time limit reached on {_fmt(d)} (the historical odds assume an "
                            "exit here)"})
    return out


def news_alerts(pos: dict, filings: list | None, news: list | None, earnings: date | None, session: date) -> list[dict]:
    from app.config import get_param
    from app.engine.context import _about, classify_filings, tag_headline
    from app.models import Candidate

    opened = _d(pos["opened_at"])
    out: list[dict] = []
    short = pos.get("direction") == "short"  # offerings and bad news help a short: no alert for them
    if filings and not short:
        f = classify_filings(filings, session)["offering"]
        if f and _d(f["filed"]) >= opened:
            out.append({"kind": "offering", "key": f"{f['form']} {f['filed']}", "level": "sell",
                        "text": f"SELL — share offering filed {_fmt(_d(f['filed']))} ({f['form']})"})
    if news and not short:
        veto = get_param("news.veto")[pos["market"]]
        probe = Candidate(pos["symbol"], pos["market"], "", session, "buy_stop", 0, 0, 0, 0, {}, 0)
        for n in news:
            tags = [t for t in tag_headline(n["title"], pos["market"]) if t in veto]
            if tags and _d(n["published"]) >= opened and _about(n["title"], probe):
                out.append({"kind": "bad_news", "key": n["title"][:200], "level": "review",
                            "text": f'Review — news: {tags[0]} — "{n["title"]}"'})
    if earnings is not None and pos["market"] == "stocks":
        n = trading_days_until(session, earnings, "stocks")
        if 0 <= n <= 2:  # the text is stored once, so it names the date rather than "in 2 days"
            out.append({"kind": "earnings", "key": earnings.isoformat(), "level": "review",
                        "text": f"Consider selling or tightening the stop — earnings on {earnings.strftime('%a %b')} "
                                f"{earnings.day} (gap risk)"})
    return out
