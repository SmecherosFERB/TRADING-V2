"""Company figures of every US or European stock in one request (TradingView's scanner: no account, no key, nothing about the user)."""
from __future__ import annotations

import math
import re

from app.providers import http
from app.providers.base import record_failure, record_success
from app.providers.universe import TV_SCAN

# our name → theirs
COLUMNS = {
    "symbol": "name", "name": "description", "sector": "sector", "industry": "industry", "country": "country", "primary": "is_primary", "kind": "subtype",
    "price": "close", "worth": "market_cap_basic", "volume": "average_volume_30d_calc", "whole_value": "enterprise_value_current",
    "profit": "net_income_ttm", "profit_year": "net_income_fy", "operating": "ebit_ttm", "operating_plain": "oper_income_ttm", "ebitda": "ebitda_ttm",
    "free_cash": "free_cash_flow_ttm", "sales": "total_revenue_ttm", "sales_growth": "total_revenue_yoy_growth_ttm", "book": "total_equity_fq",
    "net_debt": "net_debt_fq", "on_assets": "return_on_assets_fq", "piotroski": "piotroski_f_score_ttm", "dividend": "dividends_yield",
    "year": "Perf.Y", "average_200": "SMA200", "high_52w": "price_52_week_high", "reports_on": "earnings_release_next_date", "quarter": "fiscal_period_end_fq",
}
EUROPE_COLUMNS = COLUMNS | {"exchange": "exchange", "place": "market", "currency": "currency", "shares": "total_shares_outstanding_current"}
TEXT = {"symbol", "name", "sector", "industry", "country", "kind", "exchange", "place", "currency"}
EUROPE_SCAN = "https://scanner.tradingview.com/global/scan"
# the exchange's country (theirs) → (its name, the ending of its symbols at Yahoo, where the prices come from)
PLACES = {
    "germany": ("Germany", "DE"), "france": ("France", "PA"), "uk": ("United Kingdom", "L"), "italy": ("Italy", "MI"), "spain": ("Spain", "MC"), "netherlands": ("Netherlands", "AS"),
    "belgium": ("Belgium", "BR"), "switzerland": ("Switzerland", "SW"), "sweden": ("Sweden", "ST"), "norway": ("Norway", "OL"), "denmark": ("Denmark", "CO"), "finland": ("Finland", "HE"),
    "austria": ("Austria", "VI"), "portugal": ("Portugal", "LS"), "ireland": ("Ireland", "IR"), "poland": ("Poland", "WA"), "greece": ("Greece", "AT"), "romania": ("Romania", "RO"),
    "czech": ("Czechia", "PR"), "hungary": ("Hungary", "BD")}
LIMIT, NAME = 5000, "company_figures"


def _value(key: str, x):
    if key in TEXT:
        return str(x) if x is not None else ""
    if key == "primary":
        return x is True
    return float(x) if isinstance(x, int | float) and not isinstance(x, bool) and math.isfinite(x) else None


def fetch(region: str, min_price: float, min_worth: float) -> list[dict]:
    try:
        rows = _europe(min_worth) if region == "europe" else _us(min_price, min_worth)
    except Exception as e:
        record_failure(NAME, f"{type(e).__name__}: {e}")
        raise
    record_success(NAME)
    return rows


def _ask(url: str, columns: dict[str, str], where: dict) -> list[dict]:
    r = http.post(url, json=where | {"columns": list(columns.values()), "range": [0, LIMIT], "sort": {"sortBy": "market_cap_basic", "sortOrder": "desc"}})
    rows = [dict(zip(columns, (_value(k, x) for k, x in zip(columns, item["d"], strict=True)), strict=True)) for item in r.json()["data"]]
    if len(rows) < 500:
        raise ValueError(f"only {len(rows)} companies in the answer")
    return rows


def yahoo(symbol: str, place: str) -> str:
    """NOVO_B in Denmark → NOVO-B.CO, BP. in London → BP.L"""
    return f"{re.sub('[^A-Z0-9]+', '-', symbol.rstrip('.'))}.{PLACES[place][1]}"


def _europe(min_worth: float) -> list[dict]:
    rows = _ask(EUROPE_SCAN, EUROPE_COLUMNS, {"markets": list(PLACES), "filter": [
        {"left": "type", "operation": "equal", "right": "stock"}, {"left": "is_primary", "operation": "equal", "right": True}, {"left": "market_cap_basic", "operation": "egreater", "right": min_worth}]})
    return [r | {"symbol": yahoo(r["symbol"], r["place"]), "place": PLACES[r["place"]][0]} for r in rows if r["place"] in PLACES]


def _us(min_price: float, min_worth: float) -> list[dict]:
    return _ask(TV_SCAN, COLUMNS, {"filter": [{"left": "type", "operation": "equal", "right": "stock"}, {"left": "exchange", "operation": "in_range", "right": ["NASDAQ", "NYSE", "AMEX"]},
                   {"left": "close", "operation": "egreater", "right": min_price}, {"left": "market_cap_basic", "operation": "egreater", "right": min_worth}]})
