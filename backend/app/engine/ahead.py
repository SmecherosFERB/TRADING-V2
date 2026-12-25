"""What the next two weeks bring: the portfolios' checks and when their trades can be placed, days without trading, your own events."""
from __future__ import annotations

from datetime import date, timedelta

from app.config import get_param
from app.engine.hours import EXCHANGE, _calendar

DAYS = 14
CHECKS = {"core_book": "Core book check", "crypto_trend": "Fast crypto trend check", "momentum_portfolio:stocks": "Momentum check, stocks",
          "momentum_portfolio:crypto": "Momentum check, crypto"}


def next_checks(store) -> dict[str, str]:
    """The next check of the two weekly portfolios, when they are on and have prices."""
    from app.engine.corebook.live import core_now
    from app.engine.portfolio_track import core_inputs, crypto_trend_inputs, missing_prices
    from app.engine.portfolios import crypto_trend_now

    cb, ct, found = get_param("strategies.core_book"), get_param("strategies.crypto_trend"), {}
    if cb["enabled"] and not missing_prices(store, "core_book"):
        found["core_book"] = core_now(core_inputs(store), cb["capital_pct"], 1.0, cb["band_pct"] / 100, cb["market_pct"])
    if ct["enabled"] and not missing_prices(store, "crypto_trend"):
        found["crypto_trend"] = crypto_trend_now(crypto_trend_inputs(store), ct, 1.0)
    return {k: r["next_rebalance"] for k, r in found.items() if r.get("next_rebalance")}


def sessions(funds: str, start: date, end: date) -> dict[date, bool]:
    """Trading day → whether it is a short one."""
    s = _calendar(EXCHANGE[funds][0]).schedule(start_date=start, end_date=end)
    length = s["market_close"] - s["market_open"]
    return {d.date(): bool(x < length.max()) for d, x in length.items()}


def _named(day: date) -> str:
    return f"{day:%A, %b} {day.day}"


def coming(today: date, funds: str, checks: dict[str, str], events: list[dict]) -> list[dict]:
    end = today + timedelta(days=DAYS)
    cities = dict.fromkeys(["us", funds])                                    # the checks need New York's prices, whatever you buy
    open_on = {f: sessions(f, today - timedelta(days=7), end + timedelta(days=10)) for f in cities}
    out = []
    for key, on in checks.items():
        day = date.fromisoformat(on)
        if not today <= day <= end:
            continue
        coins = key.endswith("crypto") or key == "crypto_trend"
        trade = day + timedelta(days=1) if coins else min(d for d in open_on[funds] if d > day)
        out.append({"on": on, "kind": "check", "title": CHECKS[key],
                    "detail": f"Runs after the {'day ends (midnight UTC)' if coins else 'close in New York'}. New trades, if any, can be placed from {_named(trade)}."})
    for k in range(DAYS + 1):
        day = today + timedelta(days=k)
        closed = [EXCHANGE[f][1] for f in cities if day.weekday() < 5 and day not in open_on[f]]
        short = [EXCHANGE[f][1] for f in cities if open_on[f].get(day)]
        if closed:
            out.append({"on": day.isoformat(), "kind": "closed", "title": f"{' and '.join(closed)} closed", "detail": "Coins trade as always."})
        if short:
            out.append({"on": day.isoformat(), "kind": "short", "title": f"{' and '.join(short)}: a short day", "detail": "Trading ends some hours earlier."})
    for e in events:
        if today <= date.fromisoformat(e["day"]) <= end:
            blocked = ", new signals on it are blocked." if e["block"] else "."
            out.append({"on": e["day"], "kind": "event", "title": f"{e['symbol']}: {e['note']}", "detail": "From your calendar" + blocked})
    return sorted(out, key=lambda x: (x["on"], x["kind"] != "check"))
