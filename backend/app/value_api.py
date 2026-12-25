"""/api/value: undervalued stocks (the page Find), any single company next to the others, and the lists of the past months next to SPY."""
from __future__ import annotations

import json
import logging
import os
import threading
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pandas as pd
import requests
from fastapi import APIRouter, Depends, HTTPException

from app.engine import value
from app.providers import figures
from app.store import NY, BarStore

log = logging.getLogger(__name__)
FRESH, AGAIN = timedelta(hours=12), timedelta(minutes=10)
SHOWN = 300                        # the cheapest ones in the long table; any other company has its own address


class Companies:
    """The figures of all companies, asked for twice a day at most and kept on disk for when the source doesn't answer."""

    def __init__(self, file: Path, fetch: Callable = figures.fetch):
        self.file, self.fetch, self.lock = file, fetch, threading.Lock()
        self.at: datetime | None = None
        self.tried: datetime | None = None
        self.rated: pd.DataFrame | None = None

    def _keep(self, rows: list[dict], at: datetime) -> None:
        self.rated, self.at = value.rate(rows), at

    def _saved(self) -> None:
        try:
            got = json.loads(self.file.read_text(encoding="utf-8"))
            self._keep(got["rows"], datetime.fromisoformat(got["at"]))
        except FileNotFoundError:
            pass
        except (OSError, ValueError, KeyError, TypeError) as e:
            log.warning("saved company figures can't be used: %s", e)

    def get(self, now: datetime) -> tuple[pd.DataFrame, datetime]:
        with self.lock:
            if self.rated is None:
                self._saved()
            old = self.at is None or now - self.at > FRESH
            if old and (self.tried is None or now - self.tried > AGAIN or self.rated is None):
                self.tried = now
                try:
                    rows = self.fetch(value.MIN_PRICE, value.MIN_WORTH)
                    self._keep(rows, now)
                    part = self.file.with_suffix(".part")
                    part.write_text(json.dumps({"at": now.isoformat(), "rows": rows}), encoding="utf-8")
                    os.replace(part, self.file)
                except (requests.RequestException, ValueError, KeyError, TypeError, OSError) as e:
                    log.warning("company figures unavailable: %s: %s", type(e).__name__, e)
            if self.rated is None or self.at is None:
                raise HTTPException(503, "The source of company figures is not answering. Try again in a few minutes.")
            return self.rated, self.at


def make_value_router(get_conn: Callable, store: BarStore, companies: Companies) -> APIRouter:
    r = APIRouter(prefix="/api/value")

    @r.get("")
    def everything(conn=Depends(get_conn)):
        now = datetime.now(UTC)
        d, at = companies.get(now)
        today, listed = now.astimezone(NY).date(), value.pick(d)
        place = {s: n for n, s in enumerate(listed, 1)}
        cheapest = [s for s in d.index[:SHOWN] if d.at[s, "cheap"] == d.at[s, "cheap"]]
        return {"as_of": at.isoformat(), "compared": int(d["cheap"].notna().sum()), "sound": int(d["sound"].sum()), "checks": value.CHECKS,
                "rows": [value.row(d, s, today, place.get(s)) for s in dict.fromkeys([*listed, *cheapest])],
                "test": value.test(), "followed": value.followed(conn, store)}

    @r.get("/{symbol}")
    def one(symbol: str):
        now, s = datetime.now(UTC), symbol.strip().upper()
        d, at = companies.get(now)
        if s not in d.index:
            raise HTTPException(404, f"{s} is not compared: only common stocks on a US exchange, of companies worth $1 billion or more and traded for $5 million a day")
        place = {x: n for n, x in enumerate(value.pick(d), 1)}
        return {"as_of": at.isoformat(), "compared": int(d["cheap"].notna().sum()), "checks_named": value.CHECKS, **value.row(d, s, now.astimezone(NY).date(), place.get(s))}

    return r
