"""What a dollar costs in your own currency: the ECB's daily rates (frankfurter.dev), Yahoo when they don't answer.

Kept next to the price files, one small file for each currency. Shown only: no decision of the app depends on it.
"""
from __future__ import annotations

import logging
import threading
import time
from datetime import UTC, date, datetime

import pandas as pd

from app.providers import http
from app.store import BarStore

log = logging.getLogger(__name__)
CURRENCIES = ("USD", "EUR", "RON", "GBP", "CHF", "PLN", "HUF", "CZK", "SEK", "NOK", "DKK")
START, FRESH, RETRY = date(2015, 1, 1), 6 * 3600, 600
URL = "https://api.frankfurter.dev/v1/{start}..{end}"
_asked: dict[str, float] = {}
_lock = threading.Lock()


def _ecb(currency: str) -> pd.Series:
    r = http.get(URL.format(start=START, end=datetime.now(UTC).date()), params={"base": "USD", "symbols": currency}, timeout=10, retries=0)
    return pd.Series({date.fromisoformat(d): float(v[currency]) for d, v in r.json()["rates"].items()})


def _yahoo(currency: str) -> pd.Series:
    from app.providers.stocks import fetch_yahoo_chart

    s = fetch_yahoo_chart(f"{currency}=X", START)["close"]
    return pd.Series(s.to_numpy(dtype=float), index=[d.date() for d in s.index])


def _download(store: BarStore, currency: str) -> None:
    for source in (_ecb, _yahoo):
        try:
            s = source(currency).dropna().sort_index()
            if len(s) and (s > 0).all():
                path = store.root / "fx" / f"{currency}.csv"
                path.parent.mkdir(parents=True, exist_ok=True)
                part = path.with_suffix(".part")
                s.to_csv(part, header=False)
                part.replace(path)
                return
        except Exception as e:  # noqa: BLE001 - the old rates stay, the page says of which day they are
            log.warning("%s rate from %s: %s", currency, source.__name__.strip("_"), e)


def _refresh(store: BarStore, currency: str) -> None:
    with _lock:
        if time.monotonic() < _asked.get(currency, 0):
            return
        _asked[currency] = time.monotonic() + RETRY
        _download(store, currency)


def rates(store: BarStore, currency: str) -> pd.Series | None:
    """Units of `currency` for one dollar, by day. Old rates are returned at once and renewed behind the page."""
    if currency == "USD" or currency not in CURRENCIES:
        return None
    path = store.root / "fx" / f"{currency}.csv"
    if not path.exists():
        _refresh(store, currency)
    elif time.time() - path.stat().st_mtime > FRESH:
        threading.Thread(target=_refresh, args=(store, currency), daemon=True).start()
    if not path.exists():
        return None
    s = pd.read_csv(path, header=None, index_col=0).iloc[:, 0]
    return pd.Series(s.to_numpy(dtype=float), index=[date.fromisoformat(str(d)) for d in s.index])


def in_dollars(store: BarStore, close: pd.Series, currency: str) -> pd.Series | None:
    """Prices of another currency in dollars, day by day, since the first rate (pence change like pounds); None without rates."""
    if currency == "USD":
        return close
    r = rates(store, {"GBp": "GBP", "GBX": "GBP"}.get(currency, currency))
    if r is None:
        return None
    return (close / pd.Series(r.to_numpy(), index=pd.DatetimeIndex(r.index)).reindex(close.index, method="ffill")).dropna()
