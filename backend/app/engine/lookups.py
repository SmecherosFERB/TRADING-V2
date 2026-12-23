"""News, filings, sector and sentiment for the symbols that have a signal.

One lane per source: the lanes run side by side, but inside a lane the symbols go one at a time with a pause between
them. So the run waits for the slowest source instead of the sum of all of them, and no source is asked faster than
before (free sources answer bursts with refusals, and a refused offering search can't veto anything)."""
from __future__ import annotations

import contextvars
import logging
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import date

from app.engine.context import classify_filings
from app.models import Market
from app.providers.enrich import SymbolNotFound

log = logging.getLogger("app.engine.pipeline")

GIVE_UP = 3              # failures in a row after which a source is skipped for the rest of the run
EMPTY = {"news": None, "filings": None, "sector": None, "sentiment": None}


def _rate_limited(e: Exception) -> bool:
    return getattr(getattr(e, "response", None), "status_code", None) == 429


class Source:
    """One free source inside a lane. It stops being asked once it fails repeatedly."""

    def __init__(self, name: str, call: Callable[[str], object], stop_when_limited: bool = False):
        self.name, self.call, self.stop_when_limited = name, call, stop_when_limited
        self.failures, self.off = 0, False

    def ask(self, symbol: str) -> tuple[bool, object]:
        """(did it answer, what it said)"""
        if self.off:
            return False, None
        try:
            got = self.call(symbol)
        except SymbolNotFound:
            got = None                        # it works; it just knows nothing about this symbol
        except Exception as e:  # noqa: BLE001 - a missing source never blocks a signal
            self.failures += 1
            log.warning("%s unavailable for %s: %s", self.name, symbol, e)
            if self.failures >= GIVE_UP or (self.stop_when_limited and _rate_limited(e)):
                self.off = True
                log.warning("%s keeps failing; skipping it for the rest of the run", self.name)
            return False, None
        self.failures = 0
        return True, got


def look_up(market: Market, symbols: list[str], session: date, ctx, lookback: int) -> dict[str, dict]:
    """Per symbol: news, filings, sector, sentiment and which sources could not be read."""
    out = {s: {**EMPTY, "offerings": None, "unavailable": []} for s in symbols}

    def lane(work: Callable[[str], None]) -> Callable[[], None]:
        def run() -> None:
            for k, s in enumerate(symbols):
                if k and ctx.context_delay:
                    time.sleep(ctx.context_delay)
                work(s)
        return run

    def simple(key: str, label: str | None, source: Source) -> Callable[[], None]:
        def work(s: str) -> None:
            ok, got = source.ask(s)
            out[s][key] = got
            if not ok and label:
                out[s]["unavailable"].append(label)
        return lane(work)

    lanes = [simple("news", "news", Source("news", lambda s: ctx.fetch_news(s, market, ctx.now, lookback))),
             simple("sentiment", "stocktwits", Source("stocktwits", lambda s: ctx.fetch_sentiment(s, market), True))]
    if market == "stocks":
        if ctx.fetch_profile is not None:
            lanes.append(simple("sector", None, Source("sector", lambda s: (ctx.fetch_profile(s) or {}).get("sector") or None)))
        filings = Source("SEC filings", ctx.fetch_filings) if ctx.fetch_filings is not None else None
        search = (Source("offering search", lambda s: ctx.fetch_dilution_news(s, ctx.now))
                  if ctx.fetch_dilution_news is not None else None)

        def offerings(s: str) -> None:
            """The filing list settles whether there was a share offering; headlines are searched only without it."""
            d = out[s]
            if filings is not None:
                ok, d["filings"] = filings.ask(s)
                if not ok:
                    d["unavailable"].append("filings")
            if d["filings"] is not None and classify_filings(d["filings"], session)["covered"]:
                return
            if search is not None:
                ok, d["offerings"] = search.ask(s)
                if not ok:
                    d["unavailable"].append("offering search")

        lanes.append(lane(offerings))
    with ThreadPoolExecutor(max_workers=len(lanes)) as ex:
        for f in [ex.submit(contextvars.copy_context().run, run) for run in lanes]:
            f.result()
    for d in out.values():
        extra = d.pop("offerings")
        if extra:
            seen = {n["title"] for n in d["news"] or []}
            d["news"] = sorted((d["news"] or []) + [n for n in extra if n["title"] not in seen],
                               key=lambda n: n["published"], reverse=True)
        d["unavailable"].sort()
    return out
