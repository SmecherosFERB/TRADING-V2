"""Tradable universes: US stocks (TradingView scanner → static CSV) and top crypto (CoinGecko)."""
from __future__ import annotations

import csv
from pathlib import Path

from app.config import get_param
from app.models import Market
from app.providers import http
from app.providers.base import first_ok

TV_SCAN = "https://scanner.tradingview.com/america/scan"
COINGECKO_MARKETS = "https://api.coingecko.com/api/v3/coins/markets"
BINANCE_INFO = "https://data-api.binance.vision/api/v3/exchangeInfo"
STATIC_CSV = Path(__file__).resolve().parent.parent / "data" / "us_static_universe.csv"

STABLES = {
    "usdt", "usdc", "dai", "fdusd", "tusd", "usde", "usds", "pyusd", "usdd", "busd", "eurc", "frax",
    "rlusd", "usdg", "usd1", "usdy", "usyc", "usdtb", "gusd", "usdp", "lusd", "susd", "crvusd", "eurs",
}
NON_CRYPTO = {"xaut", "paxg", "figr_heloc"}
EXCLUDED_NAME_WORDS = ("Wrapped", "Staked", "Bridged")


def tv_query(min_price: float, limit: int = 3000) -> dict:
    return {
        "filter": [
            {"left": "type", "operation": "equal", "right": "stock"},
            {"left": "exchange", "operation": "in_range", "right": ["NASDAQ", "NYSE", "AMEX"]},
            {"left": "close", "operation": "greater", "right": min_price},
        ],
        "columns": ["name", "close", "average_volume_30d_calc", "market_cap_basic", "sector"],
        "range": [0, limit],
        "sort": {"sortBy": "market_cap_basic", "sortOrder": "desc"},
    }


def fetch_tradingview_rows(min_price: float) -> list[dict]:
    r = http.post(TV_SCAN, json=tv_query(min_price))
    rows = []
    for item in r.json().get("data", []):
        name, close, avg_vol, mcap, sector = item["d"]
        rows.append({"symbol": name, "close": close or 0, "avg_volume": avg_vol or 0,
                     "market_cap": mcap or 0, "sector": sector or ""})
    return rows


def fetch_tradingview_universe() -> list[str]:
    min_price = get_param("universe.min_price")
    min_dv = get_param("universe.min_dollar_volume")
    return [
        r["symbol"]
        for r in fetch_tradingview_rows(min_price)
        if r["close"] > min_price and r["close"] * r["avg_volume"] >= min_dv and is_common(r["symbol"])
    ]


def is_common(symbol: str) -> bool:
    """Preferred shares / units come back as e.g. 'BA/PA'."""
    return bool(symbol) and "/" not in symbol


def load_static_universe() -> list[str]:
    with STATIC_CSV.open(encoding="utf-8") as f:
        return [row["symbol"] for row in csv.DictReader(f) if is_common(row.get("symbol", ""))]


def _excluded_coin(c: dict) -> bool:
    sym = str(c.get("symbol", "")).lower()
    name = str(c.get("name", ""))
    return (
        sym in STABLES
        or sym in NON_CRYPTO
        or "usd" in sym
        or any(w in name for w in EXCLUDED_NAME_WORDS)
    )


def _binance_usdt_pairs() -> set[str] | None:
    try:
        r = http.get(BINANCE_INFO, params={"permissions": "SPOT"})
        return {s["symbol"] for s in r.json()["symbols"] if s.get("status", "TRADING") == "TRADING"}
    except Exception:  # noqa: BLE001 - check is optional
        return None


def fetch_crypto_universe() -> list[str]:
    n = get_param("universe.crypto_top_n")
    r = http.get(COINGECKO_MARKETS, params={"vs_currency": "usd", "order": "market_cap_desc",
                                             "per_page": 250, "page": 1})
    coins = r.json()
    if not isinstance(coins, list):
        raise ValueError(f"unexpected coingecko payload: {str(coins)[:120]}")
    pairs = _binance_usdt_pairs()
    out: list[str] = []
    for c in coins:
        if _excluded_coin(c):
            continue
        base = str(c["symbol"]).upper()
        if pairs is not None and f"{base}USDT" not in pairs:
            continue
        if base not in out:
            out.append(base)
        if len(out) >= n:
            break
    return out


def get_universe(market: Market, watchlist: list[str]) -> tuple[list[str], str]:
    if market == "stocks":
        syms, source = first_ok([("tradingview", fetch_tradingview_universe),
                                 ("static", load_static_universe)])
    else:
        syms, source = first_ok([("coingecko", fetch_crypto_universe)])
    merged = sorted({s.upper() for s in syms} | {w.strip().upper() for w in watchlist if w.strip()})
    return merged, source
