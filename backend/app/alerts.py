"""Phone alerts through ntfy, and the stale-data alarm (design: docs/superpowers/specs/2026-12-23-real-world-trading-design.md, G6).

- ntfy (ntfy.sh, free, no account): you pick a private topic name in Admin → Connections and subscribe to it in the
  ntfy phone app. The app then posts short messages to that topic only: portfolio trades to place, new BUYs, SELL/review alerts on your positions,
  a failed run, stale price data. Nothing is sent until a topic is set; the message holds symbols and actions, nothing
  about you. A topic name works like a password: use something long that nobody guesses.
- Stale data: after a run, if the benchmark's newest stored bar is more than 3 trading sessions (stocks) or 2 days
  (crypto) behind the session, the data has frozen somewhere — signals on frozen data are false.
"""
from __future__ import annotations

import logging
from datetime import UTC, date, datetime

import requests

from app.config import get_param

log = logging.getLogger(__name__)
MAX_BEHIND = {"stocks": 3, "crypto": 2}
LABEL = {"stocks": "US stocks", "crypto": "Crypto"}


def sessions_behind(last_bar: date, session: date, market: str) -> int:
    if last_bar >= session:
        return 0
    if market == "crypto":
        return (session - last_bar).days
    from app.engine.context import trading_days_until
    return trading_days_until(last_bar, session, "stocks")


def is_stale(last_bar: date, session: date, market: str) -> bool:
    return sessions_behind(last_bar, session, market) > MAX_BEHIND[market]


def run_message(market: str, buys: list[str], sells: int, stale: str | None, error: str | None,
                mismatch: list[str] | None = None, trades: str | None = None) -> str | None:
    """The one push after a run, or None when there is nothing worth a notification."""
    parts = []
    if error:
        parts.append(f"{LABEL[market]} run FAILED: {error}.")
    elif buys or sells or stale or mismatch or trades:
        parts.append(f"{LABEL[market]} run done.")
    if trades:
        parts.append(f"Portfolio trades to place: {trades}.")
    if buys:
        parts.append(f"BUY: {', '.join(buys)}.")
    if sells:
        parts.append(f"{sells} new SELL or review alert{'s' if sells != 1 else ''} on your positions.")
    if stale:
        parts.append(f"STALE DATA: {stale} — today's signals may be false.")
    if mismatch:
        parts.append(f"PRICE SOURCES DISAGREE: {mismatch[0]}{f' (+{len(mismatch) - 1} more)' if len(mismatch) > 1 else ''}.")
    if not parts:
        return None
    return " ".join([*parts, "Open the app for the details."])


def send(title: str, message: str, priority: str = "default", session=None) -> bool:
    topic = str(get_param("alerts.ntfy_topic") or "").strip()
    if not topic:
        return False
    server = str(get_param("alerts.ntfy_server") or "https://ntfy.sh").rstrip("/")
    try:
        r = (session or requests).post(f"{server}/{topic}", data=message.encode("utf-8"), timeout=10,
                                       headers={"Title": title, "Priority": priority, "Tags": "chart_with_upwards_trend"})
        return 200 <= r.status_code < 300
    except requests.RequestException as e:
        log.warning("alert not sent: %s", e.__class__.__name__)
        return False


def opening(now: datetime) -> str:
    """" (New York opens Monday 16:30)", in the server's time zone (TZ in docker-compose.yml)."""
    from app.engine.hours import trading_hours
    h = trading_hours(get_param("account.funds"), now)
    at = datetime.fromisoformat(h["closes_at" if h["open"] else "opens_at"]).astimezone()
    return f" ({h['city']} is open until {at:%H:%M})" if h["open"] else f" ({h['city']} opens {at:%A %H:%M})"


def new_trades(conn, store, now: datetime | None = None) -> str | None:
    """The portfolio trades to place, told once per weekly check: "sell GLD; buy SPY, BIL (New York opens Monday 16:30)". Symbols
    only, no amounts. When the next close brings a new check, nothing is told until then: the list may change."""
    from app import db
    from app.engine.mybook import orders
    from app.engine.portfolio_track import checked_next, waiting
    now = now or datetime.now(UTC)
    late = waiting(store).keys() | checked_next(now).keys()
    todo = [o for o in orders(conn, store) if o["key"] not in late]
    told = db.get_meta(conn, "alerts.trades") or {}
    fresh = [o for o in todo if told.get(o["key"]) != o["rebalance"]]
    if not fresh:
        return None
    db.set_meta(conn, "alerts.trades", told | {o["key"]: o["rebalance"] for o in fresh})
    conn.commit()
    sides = [(side, sorted({o["symbol"] for o in fresh if o["side"] == side})) for side in ("sell", "buy")]
    text = "; ".join(f"{side} {', '.join(symbols)}" for side, symbols in sides if symbols)
    return text + (opening(now) if any(o["market"] != "crypto" for o in fresh) else "")


def after_run(conn, market: str, summary: dict | None, error: str | None, store=None) -> None:
    """Called by the scheduler after every run (never fails the run)."""
    buys: list[str] = []
    try:
        if error is None:
            from app import db
            from app.engine.actions import apply_limits
            from app.engine.health import paused
            d = db.latest_signal_date(conn, market)
            latest = db.list_signals(conn, market=market, signal_date=d) if d else []
            rows = apply_limits(latest, db.list_positions(conn, "open"), db.get_settings(conn), paused=paused(conn))
            buys = sorted({r["symbol"] for r in rows if r["action_now"]["action"] in ("buy", "buy_half")})
    except Exception:  # noqa: BLE001
        log.exception("alert: could not list today's BUYs")
    trades = None
    if error is None and store is not None and str(get_param("alerts.ntfy_topic") or "").strip():
        try:
            trades = new_trades(conn, store)
        except Exception:  # noqa: BLE001
            log.exception("alert: could not list the portfolio trades")
    s = summary or {}
    msg = run_message(market, buys, int(s.get("position_alerts") or 0), s.get("stale_data"), error, s.get("source_mismatch"), trades)
    if msg:
        send("TRADING-V2", msg, priority="high" if (error or s.get("stale_data") or s.get("source_mismatch")) else "default")
