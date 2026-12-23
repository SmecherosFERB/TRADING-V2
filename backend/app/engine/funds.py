"""Which funds you can buy. Brokers in the EU and the UK don't sell US-listed ETFs to retail clients (the funds publish no
KID document), so the Core book's list can name their European twins instead. The decisions stay the same: they are made on
the US funds' prices; only what is bought changes. Tested 2026-12-23 (new-edges program, round 9): 0.5 points a year less
than with the US funds, the worst drop 0.4 points deeper.

Prices are kept apart from the US stocks (market "europe"), so the scanner never sees them. Every fund is the US dollar line
in London.
"""
from __future__ import annotations

import logging
import time
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta

import pandas as pd

from app.config import get_param
from app.store import BarStore, last_completed_session

log = logging.getLogger(__name__)
MARKET = "europe"
START = date(2019, 1, 1)
RETRY = 600                    # seconds before the page asks a failed source again
WRONG = 0.25                   # these funds never move this much in a day: a price this far off is in another unit
_tried: float | None = None


@dataclass(frozen=True)
class Fund:
    symbol: str
    name: str
    isin: str


EUROPEAN = {
    "SPY": Fund("VUAA", "Vanguard S&P 500 (Acc)", "IE00BFMXXD54"),
    "EFA": Fund("EXUS", "Xtrackers MSCI World ex USA (Acc)", "IE0006WW1TQ4"),
    "EEM": Fund("EIMI", "iShares Core MSCI EM IMI (Acc)", "IE00BKM4GZ66"),
    "IEF": Fund("CBU0", "iShares $ Treasury 7-10yr (Acc)", "IE00B3VWN518"),
    "TLT": Fund("DTLA", "iShares $ Treasury 20+yr (Acc)", "IE00BFM6TC58"),
    "GLD": Fund("IGLN", "iShares Physical Gold", "IE00B4ND3602"),
    "DBC": Fund("ICOM", "iShares Diversified Commodity Swap", "IE00BDFL4P12"),
    "VNQ": Fund("IDUP", "iShares US Property Yield (Dist)", "IE00B1FZSF77"),
    "BIL": Fund("IB01", "iShares $ Treasury 0-1yr (Acc)", "IE00BGSF1X88"),
}


class NoFundPrice(Exception):
    """A European fund has no price yet."""


def european() -> bool:
    return get_param("account.funds") == "european"


def needed(conn) -> bool:
    """Their prices are kept fresh while you buy them, and while you still hold some after switching back."""
    from app.engine.mybook import holdings, trades

    return european() or bool(holdings([t for t in trades(conn) if t["market"] == MARKET]))


def believable(price: float, usual: float) -> bool:
    return abs(price / usual - 1) < WRONG


def yahoo_name(symbol: str) -> str:
    return f"{symbol}.L"


def _fetch(symbol: str, start: date | None) -> tuple[pd.DataFrame, str]:
    from app.providers.stocks import fetch_yahoo_chart

    return fetch_yahoo_chart(yahoo_name(symbol), start or START), "yahoo"


def missing(store: BarStore) -> bool:
    return any(not store.path(MARKET, f.symbol).exists() for f in EUROPEAN.values())


def stands_for(symbol: str) -> str | None:
    return next((us for us, f in EUROPEAN.items() if f.symbol == symbol), None)


def refresh(store: BarStore, now: datetime | None = None, fetch=_fetch) -> list[str]:
    """Download the funds' new daily prices. Returns the ones that failed (their old prices stay)."""
    now, failed = now or datetime.now(UTC), []
    session = last_completed_session("stocks", now)
    for f in EUROPEAN.values():
        try:
            store.update(MARKET, f.symbol, lambda start, s=f.symbol: fetch(s, start), now, session=session)
        except Exception as e:  # noqa: BLE001 - one fund must not stop the others
            log.warning("European fund %s: no new price: %s", f.symbol, e)
            failed.append(f.symbol)
    return failed


def fill_missing(store: BarStore, fetch=_fetch) -> None:
    """Right after switching: get the prices now instead of with the next run."""
    global _tried
    if missing(store) and (_tried is None or time.monotonic() - _tried > RETRY):
        _tried = time.monotonic()
        refresh(store, fetch=fetch)


def adjustments(store: BarStore) -> list[tuple[str, float]]:
    """The funds whose price history was rescaled (a payout or a split) since the last call."""
    found = [(k, f) for k, f in list(store.adjustments.items()) if k[0] == MARKET]
    for k, _ in found:
        store.adjustments.pop(k)
    return [(symbol, f) for (_, symbol), f in found]


def to_buy(targets: list[dict], store: BarStore) -> list[dict]:
    """The Core book's targets in the funds you can buy: the same money in each, at that fund's own price."""
    if not european():
        return targets
    out = []
    for t in targets:
        f = EUROPEAN.get(t["symbol"]) if t["key"] == "core_book" else None
        if f is None:
            out.append(t)
            continue
        b = store.load(MARKET, f.symbol)
        if b is None or b.empty:
            raise NoFundPrice(f"{f.symbol} has no price yet; it comes with the next stocks run")
        price = float(b["close"].iloc[-1])
        if b.index[-1].date() < date.today() - timedelta(days=10):
            raise NoFundPrice(f"{f.symbol}'s newest price is from {b.index[-1].date()}")
        if not believable(price, float(b["close"].iloc[-6:].median())):
            raise NoFundPrice(f"{f.symbol}'s newest price ({price:g}) looks wrong")
        out.append(t | {"symbol": f.symbol, "market": MARKET, "close": price})
    return out
