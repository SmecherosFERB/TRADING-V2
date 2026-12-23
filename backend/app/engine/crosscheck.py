"""Price cross-check (2026-12-23): the last closes we store, compared with a second, independent source.

Free feeds can silently serve a wrong or stale close (a split not applied, a frozen bar, a bad tick); signals on a
wrong price are false. After each run the benchmark and your open positions (at most 5) are compared over their
last 5 common days. Crypto gets a wider tolerance: exchanges and USD/USDT quotes differ a little.
"""
from __future__ import annotations

import pandas as pd
import requests

TOLERANCE = {"stocks": 0.01, "crypto": 0.02}
DAYS = 5


def compare_closes(ours: pd.Series, other: pd.Series, tol: float, days: int = DAYS) -> dict:
    a = pd.Series(ours.to_numpy(dtype=float), index=[pd.Timestamp(x).date() for x in ours.index])
    b = pd.Series(other.to_numpy(dtype=float), index=[pd.Timestamp(x).date() for x in other.index])
    common = sorted(set(a.index) & set(b.index))[-days:]
    bad = []
    for d in common:
        x, y = float(a[d]), float(b[d])
        if y > 0 and abs(x / y - 1) > tol:
            bad.append({"date": d.isoformat(), "ours": round(x, 4), "other": round(y, 4), "diff_pct": round((x / y - 1) * 100, 2)})
    return {"checked": len(common), "bad": bad}


def _alpaca_closes(symbol: str, start) -> pd.Series:
    """Daily closes from Alpaca's free IEX market data, with your own Alpaca (paper) keys — sent only to Alpaca."""
    from app.config import get_param

    key, secret = str(get_param("alpaca.key_id") or ""), str(get_param("alpaca.secret") or "")
    if not (key and secret):
        raise ValueError("no second source: Stooq refused and no Alpaca keys are set")
    r = requests.get(f"https://data.alpaca.markets/v2/stocks/{symbol}/bars", timeout=15,
                     headers={"APCA-API-KEY-ID": key, "APCA-API-SECRET-KEY": secret},
                     params={"timeframe": "1Day", "start": start.isoformat(), "feed": "iex", "adjustment": "all"})
    if r.status_code != 200:
        raise ValueError(f"Alpaca market data: HTTP {r.status_code}")
    bars = r.json().get("bars") or []
    return pd.Series([float(b["c"]) for b in bars], index=pd.to_datetime([b["t"][:10] for b in bars]))


def second_opinion(market: str, symbol: str) -> pd.Series:
    """The last few weeks of closes from a source independent of the usual first choice (Yahoo): Stooq for stocks
    (then Alpaca's IEX data if Stooq refuses and your Alpaca keys are set), Yahoo's USD quote for coins (the usual
    crypto source is Binance)."""
    from datetime import date, timedelta

    from app.providers import stocks as sp

    start = date.today() - timedelta(days=25)
    if market == "stocks":
        try:
            return sp.fetch_stooq(symbol, start)["close"]
        except Exception:  # noqa: BLE001 - Stooq refuses some networks; try the next independent source
            return _alpaca_closes(symbol, start)
    return sp.fetch_yahoo_chart(f"{symbol.upper()}-USD", start)["close"]


def run_crosscheck(market: str, symbols: list[str], store, fetch) -> dict:
    """Mismatches (ours vs the second source) and the symbols the second source couldn't give, for a run summary."""
    mismatches, unavailable = [], []
    for sym in symbols:
        b = store.load(market, sym)
        if b is None or b.empty:
            continue
        try:
            other = fetch(market, sym)
        except Exception:  # noqa: BLE001 - a second opinion is best effort
            unavailable.append(sym)
            continue
        res = compare_closes(b["close"], other, TOLERANCE[market])
        for x in res["bad"]:
            mismatches.append(f"{sym} {x['date']}: {x['ours']:g} here vs {x['other']:g} elsewhere ({x['diff_pct']:+.2f}%)")
    return {"mismatches": mismatches, "unavailable": unavailable}
