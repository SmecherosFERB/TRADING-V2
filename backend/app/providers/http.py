"""Shared HTTP session with timeout and small retry/backoff."""
from __future__ import annotations

import math
import random
import threading
import time

import requests

USER_AGENT = "Mozilla/5.0 (TRADING-V2)"
TIMEOUT = 20
BACKOFF = (1, 3)
RETRY_STATUS = {429, 500, 502, 503, 504}
MAX_RETRY_AFTER = 10.0  # seconds: never wait longer than this for a server's Retry-After

_local = threading.local()


def get_session() -> requests.Session:
    s = getattr(_local, "session", None)
    if s is None:
        s = requests.Session()
        s.headers["User-Agent"] = USER_AGENT
        _local.session = s
    return s


def _wait(r: requests.Response, attempt: int) -> float:
    """The server's Retry-After (seconds, capped) when given, else the backoff with jitter so parallel workers don't
    retry in lockstep."""
    try:
        wait = float(r.headers.get("Retry-After", ""))
    except ValueError:
        wait = math.nan  # missing, or an HTTP date
    if math.isfinite(wait) and wait >= 0:
        return min(wait, MAX_RETRY_AFTER)
    return BACKOFF[attempt] * random.uniform(0.75, 1.25)


def _request(method: str, url: str, **kw) -> requests.Response:
    kw.setdefault("timeout", TIMEOUT)
    retries = min(int(kw.pop("retries", len(BACKOFF))), len(BACKOFF))
    last_exc: Exception | None = None
    for attempt in range(retries + 1):
        try:
            r = get_session().request(method, url, **kw)
            if r.status_code in RETRY_STATUS and attempt < retries:
                time.sleep(_wait(r, attempt))
                continue
            r.raise_for_status()
            return r
        except requests.HTTPError:
            raise
        except requests.RequestException as e:
            last_exc = e
            if attempt < retries:
                time.sleep(BACKOFF[attempt] * random.uniform(0.75, 1.25))
    assert last_exc is not None
    raise last_exc


def get(url: str, **kw) -> requests.Response:
    return _request("GET", url, **kw)


def post(url: str, **kw) -> requests.Response:
    return _request("POST", url, **kw)
