"""The lookups of a run: one lane per source, never two requests to the same source at once."""
import threading
import time
from datetime import UTC, date, datetime
from types import SimpleNamespace

import requests

from app.engine.lookups import look_up

DAY = date(2026, 12, 1)
NOW = datetime(2026, 12, 1, 22, tzinfo=UTC)


def ctx(**kw):
    base = dict(now=NOW, context_delay=0, fetch_news=lambda s, m, n, d: [], fetch_sentiment=lambda s, m: {"msgs_per_hour": 1.0},
                fetch_filings=None, fetch_dilution_news=None, fetch_profile=None)
    return SimpleNamespace(**(base | kw))


def headline(title, day="2026-11-30T12:00:00+00:00"):
    return {"title": title, "link": "", "source": "x", "published": day}


def test_a_source_is_asked_one_symbol_at_a_time_while_sources_overlap():
    now, most, every, peak = {}, {}, set(), [0]
    lock = threading.Lock()

    def slow(name, result):
        def f(*a):
            with lock:
                now[name] = now.get(name, 0) + 1
                most[name] = max(most.get(name, 0), now[name])
                every.add(name)
                peak[0] = max(peak[0], sum(now.values()))
            time.sleep(0.01)
            with lock:
                now[name] -= 1
            return result
        return f

    out = look_up("stocks", [f"S{i}" for i in range(8)], DAY,
                  ctx(fetch_news=slow("news", []), fetch_sentiment=slow("st", {"msgs_per_hour": 1.0}),
                      fetch_filings=slow("sec", [{"form": "8-K", "filed": "2026-11-01"}]),
                      fetch_profile=slow("profile", {"sector": "Energy"})), 7)
    assert most == {"news": 1, "st": 1, "sec": 1, "profile": 1} and peak[0] > 1
    assert out["S3"]["sector"] == "Energy" and out["S3"]["unavailable"] == []


def test_headlines_are_searched_only_when_the_filing_list_does_not_settle_it():
    asked = []

    def search(s, now):
        asked.append(s)
        return [headline(f"{s} announces share offering")]

    def filings(s):
        if s == "DOWN":
            raise RuntimeError("timeout")
        n = 100 if s == "LONG" else 3              # a full page that doesn't reach back far enough
        return [{"form": "8-K", "filed": "2026-11-30"}] * n

    out = look_up("stocks", ["DOWN", "FULL", "LONG"], DAY, ctx(fetch_filings=filings, fetch_dilution_news=search), 7)
    assert asked == ["DOWN", "LONG"]
    assert out["DOWN"]["news"][0]["title"] == "DOWN announces share offering" and out["DOWN"]["unavailable"] == ["filings"]
    assert out["FULL"]["news"] == []


def test_a_failed_offering_search_is_named_and_a_rate_limit_stops_stocktwits():
    limited = requests.HTTPError("429", response=SimpleNamespace(status_code=429))
    asked = []

    def st(s, m):
        asked.append(s)
        raise limited

    def boom(s, now):
        raise RuntimeError("google")

    out = look_up("stocks", ["A", "B"], DAY, ctx(fetch_sentiment=st, fetch_dilution_news=boom), 7)
    assert asked == ["A"]
    assert out["B"]["unavailable"] == ["offering search", "stocktwits"]
