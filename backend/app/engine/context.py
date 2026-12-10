"""Turn earnings, headlines and StockTwits data into signal context, vetoes and score points."""
from __future__ import annotations

import re
from datetime import date, timedelta
from functools import lru_cache

from app.config import get_param
from app.models import Candidate, Market
from app.store import _nyse


@lru_cache(maxsize=256)
def _pattern(phrase: str) -> re.Pattern:
    return re.compile(r"(?<![a-z0-9])" + re.escape(phrase.lower()) + r"(?![a-z0-9])")


ANTI_DILUTION = re.compile(r"anti-?dilut\w*")  # warrant "anti-dilution provisions" are not an offering


def tag_headline(title: str, market: Market) -> list[str]:
    text = ANTI_DILUTION.sub(" ", title.lower())
    return [tag for tag, words in get_param("news.tags").items()
            if any(_pattern(w).search(text) for w in words)]


EVENT_HORIZON_DAYS = 60  # calendar days of upcoming user events kept in a signal's context


def trading_days_until(start: date, target: date, market: Market) -> int:
    if target <= start:
        return (target - start).days
    if market == "crypto":
        return (target - start).days
    sched = _nyse().schedule(start_date=start + timedelta(days=1), end_date=target)
    return len(sched)


def sentiment_points(s: dict | None, baseline: float | None, history_days: int) -> tuple[float, bool, str]:
    p = get_param("sentiment")
    if not s:
        return 0, False, "unavailable"
    if s["tagged"] < p["min_tagged"]:
        return 0, False, "too few messages"
    bull = s["bullish"] / s["tagged"]
    hot = (baseline is not None and baseline > 0 and history_days >= p["min_history_days"]
           and s["msgs_per_hour"] >= p["crowded_rate_mult"] * baseline)
    if bull >= p["crowded_bullish"] and hot:
        return p["crowded_points"], True, "crowded"
    if bull < p["bearish_below"]:
        return p["bearish_points"], False, "bearish"
    return 0, False, "neutral"


def _about(title: str, c: Candidate) -> bool:
    """Crypto feeds carry industry-wide news: a coin veto needs the coin's ticker in the headline."""
    if c.market != "crypto":
        return True
    return bool(_pattern(c.symbol).search(title.lower()))


def _age_days(n: dict, day: date) -> int:
    try:
        return (day - date.fromisoformat(str(n["published"])[:10])).days
    except ValueError:
        return 0


def _fmt_day(d: date) -> str:
    return f"{d.strftime('%b')} {d.day}"


OFFERING_FORMS = {"424B4", "424B5"}
SHELF_FORMS = {"S-3", "S-3ASR", "S-1", "F-3", "F-1", "424B3"}
FREQUENT_424B2 = 3  # more 424B2 (notes/bond) filings than this in 90 days = a notes programme (banks)
FILINGS_LIMIT = 100  # rows requested from Nasdaq; a full page may not reach back far enough


def _base_form(form: str) -> str:
    return form.removesuffix("/A")


def classify_filings(filings: list[dict], signal_date: date) -> dict:
    """Offering (veto candidate), shelf warnings and recent filings around the signal date."""
    cfg = get_param("news")

    def within(f, days):
        d = date.fromisoformat(f["filed"])
        return signal_date - timedelta(days=days) <= d <= signal_date + timedelta(days=1)

    recent = [f for f in filings if within(f, 90)]
    frequent = sum(1 for f in recent if _base_form(f["form"]) == "424B2") > FREQUENT_424B2
    offers = [f for f in filings if _base_form(f["form"]) in OFFERING_FORMS and within(f, cfg["filing_offering_days"])]
    shelf = [f for f in filings if _base_form(f["form"]) in SHELF_FORMS and within(f, cfg["filing_shelf_days"])
             and not (frequent and _base_form(f["form"]) == "424B3")]
    oldest = min((date.fromisoformat(f["filed"]) for f in filings), default=None)
    covered = (len(filings) < FILINGS_LIMIT or
               (oldest is not None and oldest <= signal_date - timedelta(days=cfg["filing_offering_days"])))
    return {"offering": None if frequent or not offers else offers[0], "offering_info": offers if frequent else [],
            "shelf": shelf, "frequent": frequent, "recent": recent[:10], "covered": covered}


def build_context(c: Candidate, earnings: date | None, news: list[dict] | None, sentiment: dict | None,
                  baseline: float | None, history_days: int, unavailable: list[str],
                  events: list[dict] | None = None, filings: list[dict] | None = None
                  ) -> tuple[dict, list[str], float]:
    cfg = get_param("news")
    enabled = cfg["veto_enabled"]
    vetoes: list[str] = []

    in_days = trading_days_until(c.signal_date, earnings, c.market) if earnings else None
    skip = int(get_param("earnings.skip_days") or 0)  # the strategy's own earnings guard (see earnings_guard.py)
    if c.market == "stocks" and in_days is not None and skip and 0 <= in_days <= skip:
        when = "today" if in_days == 0 else f"in {in_days} trading days"
        vetoes.append(f"Earnings on {_fmt_day(earnings)} ({when})")

    upcoming = []
    for e in events or []:
        if e["symbol"] != c.symbol or e["market"] != c.market:
            continue
        day = date.fromisoformat(e["day"])
        if not 0 <= (day - c.signal_date).days <= EVENT_HORIZON_DAYS:
            continue
        upcoming.append({k: e[k] for k in ("id", "day", "kind", "note", "block")})
        n = trading_days_until(c.signal_date, day, c.market)
        if e["block"] and 0 <= n <= cfg["event_veto_days"] and enabled.get("event", True):
            if day == c.signal_date:
                when = "today"
            elif n == 0:  # weekend or holiday right after the signal day
                when = "before the next session"
            else:
                when = f"in {n} trading day{'s' if n != 1 else ''}"
            vetoes.append(f"Event: {e['kind']} — {e['note']} on {_fmt_day(day)} ({when})")

    fl = classify_filings(filings, c.signal_date) if filings is not None else None
    if fl and fl["offering"] and enabled.get("filing", True) and c.direction != "short":  # an offering helps a short
        f = fl["offering"]
        vetoes.append(f"Filing: {f['form']} (share offering) filed {_fmt_day(date.fromisoformat(f['filed']))}")

    tagged = [{**n, "tags": tag_headline(n["title"], c.market)} for n in (news or [])]
    for tag in cfg["veto"][c.market]:
        if not enabled.get(tag, True) or c.direction == "short":  # bad news supports a short
            continue
        if tag == "dilution" and fl is not None and fl["covered"]:  # filings are the authority when complete
            continue
        window = cfg.get("dilution_lookback_days", 30) if tag == "dilution" else cfg["lookback_days"]
        hit = next((n for n in tagged if tag in n["tags"] and _about(n["title"], c)
                    and -1 <= _age_days(n, c.signal_date) <= window), None)  # newest first; -1 = after hours (UTC)
        if hit:
            vetoes.append(f'News: {tag} — "{hit["title"]}"')

    points, crowded, label = sentiment_points(sentiment, baseline, history_days)
    sent = None
    if sentiment:
        sent = {"bullish_pct": round(sentiment["bullish"] / sentiment["tagged"], 3) if sentiment["tagged"] else None,
                "tagged": sentiment["tagged"], "msgs_per_hour": sentiment["msgs_per_hour"],
                "baseline": baseline, "crowded": crowded, "label": label}
    ctx = {"earnings_date": earnings.isoformat() if earnings else None, "earnings_in_days": in_days,
           "news": tagged[:10], "sentiment": sent, "vetoed": bool(vetoes), "unavailable": list(unavailable),
           "events": upcoming, "filings": fl["recent"] if fl else [], "shelf": fl["shelf"] if fl else []}
    return ctx, vetoes, points
