"""/api/value: undervalued stocks (the page Find), any single company next to the others, and the lists of the past months next to SPY."""
from __future__ import annotations

import json
import logging
import os
import threading
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Literal

import pandas as pd
import requests
from fastapi import APIRouter, Depends, HTTPException, Query

from app.engine import value
from app.providers import figures
from app.providers.look import is_foreign
from app.store import NY, BarStore

log = logging.getLogger(__name__)
FRESH, AGAIN = timedelta(hours=12), timedelta(minutes=10)
SHOWN = 300                        # the cheapest ones in the long table; any other company has its own address


class Companies:
    """The figures of all companies, asked for twice a day at most and kept on disk for when the source doesn't answer."""

    def __init__(self, file: Path, fetch: Callable = figures.fetch, region: value.Region = value.US):
        self.file, self.fetch, self.region, self.lock = file, fetch, region, threading.Lock()
        self.at: datetime | None = None
        self.tried: datetime | None = None
        self.rated: pd.DataFrame | None = None

    def _keep(self, rows: list[dict], at: datetime) -> None:
        self.rated, self.at = value.rate(rows, self.region), at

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
                    rows = self.fetch(self.region.name, self.region.min_price, self.region.min_worth)
                    self._keep(rows, now)
                    part = self.file.with_suffix(".part")
                    part.write_text(json.dumps({"at": now.isoformat(), "rows": rows}), encoding="utf-8")
                    os.replace(part, self.file)
                except (requests.RequestException, ValueError, KeyError, TypeError, OSError) as e:
                    log.warning("company figures unavailable: %s: %s", type(e).__name__, e)
            if self.rated is None or self.at is None:
                raise HTTPException(503, "The source of company figures is not answering. Try again in a few minutes.")
            return self.rated, self.at


def make_value_router(get_conn: Callable, store: BarStore, companies: dict[str, Companies]) -> APIRouter:
    r = APIRouter(prefix="/api/value")

    @r.get("")
    def everything(region: Literal["us", "europe"] = "us", place: str = Query("", max_length=40), conn=Depends(get_conn)):
        now = datetime.now(UTC)
        d, at = companies[region].get(now)
        today, listed = now.astimezone(NY).date(), value.pick(d)
        rank = {s: n for n, s in enumerate(listed, 1)}
        known = d[d["cheap"].notna() & ((d["place"] == place) if place else True)]
        cheapest = known.index[:SHOWN]
        return {"as_of": at.isoformat(), "region": region, "compared": int(d["cheap"].notna().sum()), "sound": int(d["sound"].sum()), "checks": value.CHECKS,
                "places": sorted(d.loc[d["cheap"].notna(), "place"].unique()) if region == "europe" else [],
                "rows": [value.row(d, s, today, rank.get(s)) for s in dict.fromkeys([*listed, *cheapest])],
                "test": value.test(), "followed": value.followed(conn, store, value.REGIONS[region])}

    @r.get("/{symbol}")
    def one(symbol: str):
        now, s = datetime.now(UTC), symbol.strip().upper()
        region = "europe" if is_foreign(s) else "us"
        d, at = companies[region].get(now)
        if s not in d.index:
            raise HTTPException(404, f"{s} is not compared: only common stocks {'on a European' if region == 'europe' else 'on a US'} exchange, of companies big and traded enough")
        place = {x: n for n, x in enumerate(value.pick(d), 1)}
        return {"as_of": at.isoformat(), "region": region, "compared": int(d["cheap"].notna().sum()), "checks_named": value.CHECKS, **value.row(d, s, now.astimezone(NY).date(), place.get(s))}

    return r
