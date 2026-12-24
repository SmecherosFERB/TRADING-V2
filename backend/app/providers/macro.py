"""Market-wide inputs: breadth/uptrend CSVs, VIX, BTC dominance, perpetual funding."""
from __future__ import annotations

import io
from datetime import date, timedelta

import pandas as pd
from requests.utils import default_user_agent

from app.providers import http
from app.providers.base import first_ok, record_failure, record_success
from app.providers.stocks import fetch_yahoo_chart

BREADTH_URL = "https://tradermonty.github.io/market-breadth-analysis/market_breadth_data.csv"
UPTREND_URL = (
    "https://raw.githubusercontent.com/tradermonty/uptrend-dashboard/main/data/uptrend_ratio_timeseries.csv"
)
CBOE_VIX = "https://cdn.cboe.com/api/global/us_indices/daily_prices/VIX_History.csv"
FRED_VIX = "https://fred.stlouisfed.org/graph/fredgraph.csv?id=VIXCLS"
FRED_HEADERS = {"User-Agent": default_user_agent()}   # it hangs up on a program that calls itself Mozilla
COINGECKO_GLOBAL = "https://api.coingecko.com/api/v3/global"
BINANCE_FUNDING = "https://fapi.binance.com/fapi/v1/premiumIndex"
OKX_FUNDING = "https://www.okx.com/api/v5/public/funding-rate"


def _csv(url: str, **kw) -> pd.DataFrame:
    return pd.read_csv(io.StringIO(http.get(url, **kw).text))


def fetch_breadth() -> pd.DataFrame:
    def go():
        df = _csv(BREADTH_URL)
        df.index = pd.DatetimeIndex(pd.to_datetime(df.pop("Date")), name="date")
        return df.sort_index()

    return first_ok([("breadth_csv", go)])[0]


def fetch_uptrend() -> pd.DataFrame:
    def go():
        df = _csv(UPTREND_URL)
        df = df[df["worksheet"] == "all"].copy()
        df.index = pd.DatetimeIndex(pd.to_datetime(df.pop("date")), name="date")
        return df.sort_index()

    return first_ok([("uptrend_csv", go)])[0]


def fetch_vix() -> pd.Series:
    def cboe():                                       # the exchange itself, updated after the close
        df = _csv(CBOE_VIX, timeout=10, retries=0)
        s = pd.to_numeric(df["CLOSE"], errors="coerce")
        s.index = pd.DatetimeIndex(pd.to_datetime(df["DATE"]), name="date")
        return s.dropna().sort_index()

    def fred():
        df = _csv(FRED_VIX, timeout=10, retries=0, headers=FRED_HEADERS)
        date_col, val_col = df.columns[0], df.columns[1]
        s = pd.to_numeric(df[val_col], errors="coerce")
        s.index = pd.DatetimeIndex(pd.to_datetime(df[date_col]), name="date")
        return s.dropna().sort_index()

    def yahoo():
        return fetch_yahoo_chart("^VIX", date.today() - timedelta(days=60))["close"]

    return first_ok([("cboe", cboe), ("yahoo_vix", yahoo), ("fred", fred)])[0]


def fetch_btc_dominance() -> float:
    def go():
        return float(http.get(COINGECKO_GLOBAL).json()["data"]["market_cap_percentage"]["btc"])

    return first_ok([("coingecko_global", go)])[0]


def _binance_funding(base: str) -> float:
    return float(http.get(BINANCE_FUNDING, params={"symbol": f"{base}USDT"}).json()["lastFundingRate"])


def _okx_funding(base: str) -> float:
    data = http.get(OKX_FUNDING, params={"instId": f"{base}-USDT-SWAP"}).json()["data"]
    return float(data[0]["fundingRate"])


def _ccxt_gate_funding(base: str) -> float:
    from app.providers.crypto import _exchange

    return float(_exchange("gate").fetch_funding_rate(f"{base}/USDT:USDT")["fundingRate"])


def fetch_funding(bases: list[str]) -> dict[str, float]:
    out: dict[str, float] = {}
    for base in bases:
        for name, fn in (("binance_funding", _binance_funding), ("okx_funding", _okx_funding),
                         ("ccxt_gate_funding", _ccxt_gate_funding)):
            try:
                out[base] = fn(base)
                record_success(name)
                break
            except Exception as e:  # noqa: BLE001
                record_failure(name, f"{base}: {e}")
    return out
