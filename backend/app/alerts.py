"""Phone alerts through ntfy, and the stale-data alarm (design: docs/superpowers/specs/2026-12-23-real-world-trading-design.md, G6).

- ntfy (ntfy.sh, free, no account): you pick a private topic name in Admin → Connections and subscribe to it in the
  ntfy phone app. The app then posts short messages to that topic only: portfolio trades to place, new BUYs, SELL/review alerts on your positions,
  a failed run, stale price data. Nothing is sent until a topic is set; the message holds symbols and actions, nothing
  about you. A topic name works like a password: use something long that nobody guesses.
- An alert that can't go out, or comes at night, waits and is sent later. Each piece of news is told once.
- Stale data: after a run, if the benchmark's newest stored bar is more than 3 trading sessions (stocks) or 2 days
  (crypto) behind the session, the data has frozen somewhere — signals on frozen data are false.
"""
from __future__ import annotations

import logging
from datetime import UTC, date, datetime, timedelta

import requests

from app.config import get_param

log = logging.getLogger(__name__)
MAX_BEHIND = {"stocks": 3, "crypto": 2}
OUTBOX = "alerts.outbox"
REMIND = 2                     # sessions after the check
KEEP, STUCK = timedelta(hours=24), timedelta(hours=4)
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
                mismatch: list[str] | None = None, trades: str | None = None, forgotten: str | None = None) -> str | None:
    """The one push after a run, or None when there is nothing worth a notification."""
    parts = []
    if error:
        parts.append(f"{LABEL[market]} run FAILED: {error}.")
    elif buys or sells or stale or mismatch or trades or forgotten:
        parts.append(f"{LABEL[market]} run done.")
    if trades:
        parts.append(f"Portfolio trades to place: {trades}.")
    if forgotten:
        parts.append(f"Still on your list: {forgotten}. Placed them already? Confirm them on the page Today.")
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
    return _named(fresh, now)


def _named(orders: list[dict], now: datetime) -> str:
    sides = [(side, sorted({o["symbol"] for o in orders if o["side"] == side})) for side in ("sell", "buy")]
    text = "; ".join(f"{side} {', '.join(symbols)}" for side, symbols in sides if symbols)
    return text + (opening(now) if any(o["market"] != "crypto" for o in orders) else "")


def forgotten_trades(conn, store, now: datetime | None = None) -> str | None:
    """Told trades that are still on the list two sessions after their check, once per check. In the past a day or two late cost
    nothing, a week late made the worst drop 4 points deeper. Only for those who confirm their trades in the app."""
    from app import db
    from app.engine.mybook import orders, trades
    from app.engine.portfolio_track import market_of, waiting
    from app.store import last_completed_session
    if not trades(conn):
        return None
    now = now or datetime.now(UTC)
    told, reminded, late = db.get_meta(conn, "alerts.trades") or {}, db.get_meta(conn, "alerts.reminded") or {}, waiting(store, now)
    old = []
    for o in orders(conn, store):
        k, on, market = o["key"], o["rebalance"], market_of(o["key"])
        if k not in late and told.get(k) == on and reminded.get(k) != on and sessions_behind(date.fromisoformat(on), last_completed_session(market, now), market) >= REMIND:
            old.append(o)
    if not old:
        return None
    db.set_meta(conn, "alerts.reminded", reminded | {o["key"]: o["rebalance"] for o in old})
    return _named(old, now)


def quiet(now: datetime) -> bool:
    """Night where the server is (TZ in docker-compose.yml): nothing can be done about an alert then, so it waits."""
    if not get_param("alerts.quiet"):
        return False
    start, end = (get_param(f"alerts.{k}")["hour"] * 60 + get_param(f"alerts.{k}")["minute"] for k in ("quiet_from", "quiet_until"))
    t = now.astimezone()
    minute = t.hour * 60 + t.minute
    return start <= minute < end if start <= end else minute >= start or minute < end


def deliver(conn, now: datetime | None = None, text: str | None = None, priority: str = "default", session=None) -> bool:
    """Send what is waiting, and `text` with it, as one push. What can't go now (night, no internet, ntfy down) stays for the
    next try, every ten minutes, for a day."""
    from app import db
    now = now or datetime.now(UTC)
    topic = str(get_param("alerts.ntfy_topic") or "").strip()
    old = db.get_meta(conn, OUTBOX) or []
    out = [m for m in old if topic and now - datetime.fromisoformat(m["at"]) < KEEP]
    if text and topic:
        out.append({"text": text, "priority": priority, "at": now.isoformat()})
    if out != old:
        db.set_meta(conn, OUTBOX, out)          # written down first: a restart doesn't lose it
    if not out or quiet(now):
        return False
    if not send("TRADING-V2", "\n".join(m["text"] for m in out), "high" if any(m["priority"] == "high" for m in out) else "default", session):
        return False
    db.set_meta(conn, OUTBOX, [])
    return True


def _new(conn, key: str, value) -> bool:
    """True when this wasn't told yet: a run that is repeated, or fails every hour, is told once."""
    from app import db
    if db.get_meta(conn, f"alerts.told.{key}") == value:
        return False
    db.set_meta(conn, f"alerts.told.{key}", value)
    return True


def _trades_told(conn, store, now: datetime) -> tuple[str | None, str | None]:
    if store is None:
        return None, None
    try:
        return new_trades(conn, store, now), forgotten_trades(conn, store, now)
    except Exception:  # noqa: BLE001
        log.exception("alert: could not list the portfolio trades")
        return None, None


def after_run(conn, market: str, summary: dict | None, error: str | None, store=None, now: datetime | None = None, session=None) -> None:
    """Called by the scheduler after every run (never fails the run)."""
    from app import db
    if not str(get_param("alerts.ntfy_topic") or "").strip():
        return
    now = now or datetime.now(UTC)
    day = now.astimezone().date().isoformat()
    if error is not None:
        trades = _trades_told(conn, store, now)[0]               # the prices may be there although the signals failed
        news = _new(conn, f"failed.{market}", day)               # one a day; the hourly retries go on in silence
        if news or trades:
            deliver(conn, now, run_message(market, [], 0, None, error, trades=trades), "high", session)
        return
    buys = []
    try:
        from app.engine.actions import apply_limits
        from app.engine.health import paused
        d = db.latest_signal_date(conn, market)
        latest = db.list_signals(conn, market=market, signal_date=d) if d else []
        rows = apply_limits(latest, db.list_positions(conn, "open"), db.get_settings(conn), paused=paused(conn))
        found = {r["symbol"] for r in rows if r["action_now"]["action"] in ("buy", "buy_half")}
        told = db.get_meta(conn, f"alerts.told.buys.{market}") or {}
        before = set(told["symbols"]) if told.get("day") == str(d) else set()
        buys = sorted(found - before)
        db.set_meta(conn, f"alerts.told.buys.{market}", {"day": str(d), "symbols": sorted(found | before)})
    except Exception:  # noqa: BLE001
        log.exception("alert: could not list today's BUYs")
    trades, forgotten = _trades_told(conn, store, now)
    s = summary or {}
    stale, mismatch = s.get("stale_data"), s.get("source_mismatch")
    stale = stale if stale and _new(conn, f"stale.{market}", day) else None
    mismatch = mismatch if mismatch and _new(conn, f"mismatch.{market}", day) else None
    msg = run_message(market, buys, int(s.get("position_alerts") or 0), stale, None, mismatch, trades, forgotten)
    if db.get_meta(conn, f"alerts.told.failed.{market}"):
        db.set_meta(conn, f"alerts.told.failed.{market}", None)
        msg = msg or f"{LABEL[market]} run works again."
    deliver(conn, now, msg, "high" if stale or mismatch else "default", session)


def _signed(pct: float) -> str:
    return f"{pct:+.1f}%".replace("-", "−")


def weekly(conn, store, now: datetime | None = None, session=None) -> bool:
    """Once a week, on Saturday: how your account did next to SPY, and which checks come. In percent only: ntfy may be public."""
    from app.engine.account_now import account_now, last_week
    from app.engine.ahead import CHECKS, next_checks
    now = now or datetime.now(UTC)
    local = now.astimezone()
    if not (get_param("alerts.weekly") and str(get_param("alerts.ntfy_topic") or "").strip()) or local.weekday() != 5 or quiet(now):
        return False
    d = account_now(conn, store)
    week = last_week(d)
    if week is None or not d["positions_open"] or not _new(conn, "weekly", local.date().isoformat()):
        return False
    since = datetime.fromisoformat(d["since"])
    text = f"Your week: {_signed(week['account'])}, SPY {_signed(week['spy'])}."
    if (local.replace(tzinfo=None) - since).days > 13:
        text += f" Since {since:%b %-d, %Y}: {_signed(d['total_pct'])}, SPY {_signed(d['spy']['return_pct'])}."
    soon = [(on, CHECKS[k]) for k, on in next_checks(store).items() if 0 <= (date.fromisoformat(on) - local.date()).days < 7]
    if soon:
        text += " Coming: " + ", ".join(f"{name} on {date.fromisoformat(on):%A}" for on, name in sorted(soon)) + "."
    return deliver(conn, now, text, session=session)


def stuck(conn, now: datetime | None = None, session=None) -> None:
    """A run that never ends blocks every later run of its market, and nothing else would say so."""
    now = now or datetime.now(UTC)
    for r in conn.execute("SELECT id, market, started_at FROM runs WHERE status = 'running'").fetchall():
        if now - datetime.fromisoformat(r["started_at"]) > STUCK and _new(conn, f"stuck.{r['market']}", r["id"]):
            log.error("the %s run #%d has been running since %s: restart the app", r["market"], r["id"], r["started_at"])
            deliver(conn, now, f"{LABEL[r['market']]} run has been running for more than {STUCK.seconds // 3600} hours and is probably stuck. Restart the app.", "high", session)


NO_BACKUP = timedelta(days=3)


def no_backup(conn, data, why: str, now: datetime | None = None, session=None) -> None:
    """The daily backup has failed for days (a full disk, a damaged database): told once, until one works again."""
    from app import backup
    now = now or datetime.now(UTC)
    last = next((b for b in backup.listed(data) if b["kind"] == "daily"), None)
    if last and now - datetime.fromisoformat(last["at"]) < NO_BACKUP or not _new(conn, "no_backup", last["name"] if last else "none yet"):
        return
    since = f"since {datetime.fromisoformat(last['at']).astimezone():%b %-d}" if last else "yet"
    deliver(conn, now, f"No daily backup {since}: {why[:200]}. Look at Admin → Health.", "high", session)
