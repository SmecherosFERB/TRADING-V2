"""Shared HTTP session with timeout and small retry/backoff."""
from __future__ import annotations

import threading
import time

import requests

USER_AGENT = "Mozilla/5.0 (TRADING-V2)"
TIMEOUT = 20
BACKOFF = (1, 3)
RETRY_STATUS = {429, 500, 502, 503, 504}

_local = threading.local()


def get_session() -> requests.Session:
    s = getattr(_local, "session", None)
    if s is None:
        s = requests.Session()
        s.headers["User-Agent"] = USER_AGENT
        _local.session = s
    return s


def _request(method: str, url: str, **kw) -> requests.Response:
    kw.setdefault("timeout", TIMEOUT)
    retries = min(int(kw.pop("retries", len(BACKOFF))), len(BACKOFF))
    last_exc: Exception | None = None
    for attempt in range(retries + 1):
        try:
            r = get_session().request(method, url, **kw)
            if r.status_code in RETRY_STATUS and attempt < retries:
                time.sleep(BACKOFF[attempt])
                continue
            r.raise_for_status()
            return r
        except requests.HTTPError:
            raise
        except requests.RequestException as e:
            last_exc = e
            if attempt < retries:
                time.sleep(BACKOFF[attempt])
    assert last_exc is not None
    raise last_exc


def get(url: str, **kw) -> requests.Response:
    return _request("GET", url, **kw)


def post(url: str, **kw) -> requests.Response:
    return _request("POST", url, **kw)
