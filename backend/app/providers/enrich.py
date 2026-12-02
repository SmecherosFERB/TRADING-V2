"""Export-time company/sector context (best effort): profile, short interest, sector ETF, big moves."""
from __future__ import annotations

import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor, wait
from datetime import date, datetime, timedelta

import pandas as pd

from app.engine.setups.base import clean
from app.indicators import sma
from app.providers import http
from app.providers.base import record_failure, record_success

TV_SCAN = "https://scanner.tradingview.com/america/scan"
NASDAQ_SHORT = "https://api.nasdaq.com/api/quote/{sym}/short-interest"
NASDAQ_INSIDERS = "https://api.nasdaq.com/api/company/{sym}/insider-trades"
EXCHANGES = ("NASDAQ", "NYSE", "AMEX")
FAST_TIMEOUT = 5  # seconds per request; the export waits at most `budget` seconds overall
SECTOR_ETF = {
    "Technology Services": "XLK", "Electronic Technology": "XLK", "Health Technology": "XLV", "Health Services": "XLV",
    "Finance": "XLF", "Energy Minerals": "XLE", "Utilities": "XLU", "Consumer Non-Durables": "XLP",
    "Consumer Durables": "XLY", "Retail Trade": "XLY", "Consumer Services": "XLY", "Producer Manufacturing": "XLI",
    "Industrial Services": "XLI", "Commercial Services": "XLI", "Distribution Services": "XLI", "Transportation": "IYT",
    "Process Industries": "XLB", "Non-Energy Minerals": "XLB", "Communications": "XLC",
}
INDUSTRY_ETF = {
    "Biotechnology": "XBI", "Semiconductors": "SMH", "Packaged Software": "IGV",
    "Internet Software/Services": "IGV", "Regional Banks": "KRE", "Oil & Gas Production": "XOP",
    "Pharmaceuticals: Major": "XLV", "Medical Specialties": "IHI", "Aerospace & Defense": "ITA",
    "Homebuilding": "XHB", "Real Estate Investment Trusts": "XLRE", "Precious Metals": "GDX",
}


def sector_etf(sector: str, industry: str) -> str:
    return INDUSTRY_ETF.get(industry) or SECTOR_ETF.get(sector) or "SPY"


def fetch_profile(symbol: str) -> dict:
    tickers = [f"{ex}:{symbol}" for ex in EXCHANGES]
    try:
        r = http.post(TV_SCAN, json={"symbols": {"tickers": tickers}, "columns": [
            "name", "sector", "industry", "float_shares_outstanding", "premarket_close", "premarket_change"]},
            timeout=FAST_TIMEOUT, retries=0)
        rows = r.json().get("data", [])
        if not rows:
            raise ValueError("symbol not found")
        _, sector, industry, flt, pre, pre_chg = rows[0]["d"]
    except Exception as e:
        record_failure("tradingview_profile", f"{symbol}: {e}")
        raise
    record_success("tradingview_profile")
    return {"sector": sector or "", "industry": industry or "", "float_shares": flt,
            "premarket_close": pre, "premarket_change": pre_chg}


def fetch_short_interest(symbol: str) -> dict:
    try:
        r = http.get(NASDAQ_SHORT.format(sym=symbol.replace(".", "%5E")), params={"assetClass": "stocks"},
                     headers={"Accept": "application/json", "User-Agent": "Mozilla/5.0"},
                     timeout=FAST_TIMEOUT, retries=0)
        row = r.json()["data"]["shortInterestTable"]["rows"][0]
    except Exception as e:
        record_failure("nasdaq_short_interest", f"{symbol}: {e}")
        raise
    record_success("nasdaq_short_interest")
    settle = datetime.strptime(row["settlementDate"], "%m/%d/%Y").date().isoformat()
    return {"shares": int(str(row["interest"]).replace(",", "")), "days_to_cover": float(row["daysToCover"]),
            "settlement_date": settle}


def _num(v) -> float:
    """Nasdaq number strings: "1,028,348", "(125,865)" (negative), "$12.10"."""
    t = str(v).strip().replace(",", "").replace("$", "")
    neg = t.startswith("(") and t.endswith(")")
    t = t.strip("()")
    return -float(t) if neg else float(t)


def fetch_insiders(symbol: str) -> dict:
    """Insider trades from Nasdaq: 3/12-month counts, net shares and the latest 10 transactions.
    Raises on any shape change, so callers report it as unavailable."""
    try:
        r = http.get(NASDAQ_INSIDERS.format(sym=symbol.replace(".", "%5E")),
                     params={"limit": 10, "type": "ALL", "sortColumn": "lastDate", "sortOrder": "DESC"},
                     headers={"Accept": "application/json", "User-Agent": "Mozilla/5.0"},
                     timeout=FAST_TIMEOUT, retries=0)
        d = r.json()["data"]
        trades = {row["insiderTrade"]: row for row in d["numberOfTrades"]["rows"]}
        shares = {row["insiderTrade"]: row for row in d["numberOfSharesTraded"]["rows"]}
        buys, sells, net = trades["Number of Open Market Buys"], trades["Number of Sells"], shares["Net Activity"]
        summary = {"buys_3m": int(_num(buys["months3"])), "sells_3m": int(_num(sells["months3"])),
                   "buys_12m": int(_num(buys["months12"])), "sells_12m": int(_num(sells["months12"])),
                   "net_shares_3m": int(_num(net["months3"])), "net_shares_12m": int(_num(net["months12"]))}
        rows = (d.get("transactionTable") or {}).get("table", {}).get("rows") or []
        out = []
        for t in rows[:10]:
            price = str(t.get("lastPrice") or "").strip()
            out.append({"insider": t["insider"], "relation": t.get("relation") or "",
                        "date": datetime.strptime(t["lastDate"], "%m/%d/%Y").date().isoformat(),
                        "type": t.get("transactionType") or "", "shares": int(_num(t["sharesTraded"])),
                        "price": _num(price) if price else None})
    except Exception as e:
        record_failure("nasdaq_insiders", f"{symbol}: {e}")
        raise
    record_success("nasdaq_insiders")
    return {"summary": summary, "trades": out}


def _ret(c: pd.Series, months: int) -> float | None:
    if c.empty:
        return None
    since = c.index[-1] - pd.DateOffset(months=months)
    if c.index[0] > since:
        return None
    past = c.asof(since)
    return None if pd.isna(past) or past <= 0 else float(c.iloc[-1] / past - 1)


def big_moves(bars: pd.DataFrame | None, signal_date, news: list[dict] | None = None, window: int = 60) -> list[dict]:
    if bars is None or bars.empty:
        return []
    b = clean(bars)
    b = b[b.index <= pd.Timestamp(signal_date)]
    ret = b["close"].pct_change()
    vol_ratio = b["volume"] / b["volume"].rolling(20, min_periods=5).mean().shift(1)
    recent = ret.iloc[-window:].dropna()
    big = recent[recent.abs() >= 0.05]
    top = big.reindex(big.abs().sort_values(ascending=False).index[:5]).sort_index()  # 5 largest, by date
    out = []
    for ts, r in top.items():
        d = ts.date()
        heads = [n["title"] for n in news or []
                 if abs((date.fromisoformat(n["published"][:10]) - d).days) <= 1]
        vr = vol_ratio.get(ts)
        out.append({"date": d.isoformat(), "change": round(float(r), 4),
                    "volume_ratio": None if vr is None or pd.isna(vr) else round(float(vr), 2), "headlines": heads})
    return out


def _dated_headlines(moves: list[dict], sym: str, market: str, fetch_dated: Callable, deadline: float) -> None:
    pool = ThreadPoolExecutor(max_workers=5)
    try:
        futs = {}
        for m in moves:
            d = date.fromisoformat(m["date"])
            futs[pool.submit(fetch_dated, sym, market, d - timedelta(days=1), d + timedelta(days=2))] = m
        wait(list(futs), timeout=max(0.0, min(deadline - time.monotonic(), 6.0)))
        for f, m in futs.items():
            if f.done() and f.exception() is None:
                m["search_headlines"] = [n["title"] for n in f.result()][:5]
    finally:
        pool.shutdown(wait=False, cancel_futures=True)


def build_enrichment(signal: dict, bars: pd.DataFrame | None, fetch_profile: Callable = fetch_profile,
                     fetch_short: Callable = fetch_short_interest, fetch_bars: Callable | None = None,
                     budget: float = 10.0, fetch_dated: Callable | None = None,
                     fetch_insiders: Callable | None = None) -> dict:
    """Profile, short interest and sector ETF fetched in parallel; whatever is not back within `budget`
    seconds is reported as unavailable (the export never waits longer)."""
    news = (signal.get("context") or {}).get("news") or []
    out = {"profile": None, "short": None, "etf": None, "insiders": None,
           "big_moves": big_moves(bars, signal["signal_date"], news), "unavailable": []}
    sym = signal["symbol"]
    deadline = time.monotonic() + budget
    if fetch_dated is not None and out["big_moves"]:
        _dated_headlines(out["big_moves"], sym, signal["market"], fetch_dated, deadline)
    if signal["market"] != "stocks":
        return out
    pool = ThreadPoolExecutor(max_workers=4)
    try:
        f_prof = pool.submit(fetch_profile, sym)
        f_short = pool.submit(fetch_short, sym)
        f_ins = pool.submit(fetch_insiders, sym) if fetch_insiders is not None else None

        def etf_job():
            try:
                p = f_prof.result(timeout=max(0.0, deadline - time.monotonic()))
            except Exception:  # noqa: BLE001
                p = {}
            if fetch_bars is None:
                raise RuntimeError("no bar fetcher")
            etf_sym = sector_etf(p.get("sector", ""), p.get("industry", ""))
            return etf_sym, fetch_bars(etf_sym)

        f_etf = pool.submit(etf_job)
        wait([f for f in (f_prof, f_short, f_etf, f_ins) if f is not None], timeout=max(0.0, deadline - time.monotonic()))

        def get(f):
            return f.result() if f.done() and f.exception() is None else None

        out["profile"] = get(f_prof)
        if out["profile"] is None:
            out["unavailable"].append("profile")
        sh = get(f_short)
        if sh is not None:
            flt = (out["profile"] or {}).get("float_shares")
            sh["pct_float"] = round(sh["shares"] / flt, 4) if flt else None
            out["short"] = sh
        else:
            out["unavailable"].append("short_interest")
        etf_res = get(f_etf)
        if f_ins is not None:
            out["insiders"] = get(f_ins)
            if out["insiders"] is None:
                out["unavailable"].append("insiders")
    finally:
        pool.shutdown(wait=False, cancel_futures=True)
    try:
        if etf_res is None:
            raise RuntimeError("sector ETF not available in time")
        etf_sym, etf_bars = etf_res
        e = clean(etf_bars)
        e = e[e.index <= pd.Timestamp(signal["signal_date"])]
        if e.empty:
            raise ValueError("no ETF bars up to the signal date")
        c = e["close"]
        s50, s200 = sma(c, 50).iloc[-1], sma(c, 200).iloc[-1]
        etf_3m = _ret(c, 3)
        stock_3m = None
        if bars is not None and not bars.empty:
            sb = clean(bars)
            stock_3m = _ret(sb[sb.index <= pd.Timestamp(signal["signal_date"])]["close"], 3)
        out["etf"] = {"symbol": etf_sym, "as_of": e.index[-1].date().isoformat(), "ret_1m": _ret(c, 1),
                      "ret_3m": etf_3m, "above_sma50": None if pd.isna(s50) else bool(c.iloc[-1] > s50),
                      "above_sma200": None if pd.isna(s200) else bool(c.iloc[-1] > s200),
                      "rs_3m": (stock_3m - etf_3m) if stock_3m is not None and etf_3m is not None else None}
    except Exception:  # noqa: BLE001
        out["unavailable"].append("sector_etf")
    return out
