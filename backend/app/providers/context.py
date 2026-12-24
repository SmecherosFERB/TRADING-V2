"""Signal context sources: next earnings dates, recent headlines, StockTwits sentiment."""
from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from datetime import UTC, date, datetime, timedelta
from email.utils import parsedate_to_datetime

from app.models import Market
from app.providers import http
from app.providers.base import first_ok, record_failure, record_success

TV_SCAN = "https://scanner.tradingview.com/america/scan"
NASDAQ_EARNINGS = "https://api.nasdaq.com/api/calendar/earnings"
YAHOO_RSS = "https://feeds.finance.yahoo.com/rss/2.0/headline"
GOOGLE_RSS = "https://news.google.com/rss/search"
STOCKTWITS = "https://api.stocktwits.com/api/2/streams/symbol/{sym}.json"
EXCHANGES = ("NASDAQ", "NYSE", "AMEX")
MAX_ITEMS = 20


def _tv_earnings(symbols: list[str]) -> dict[str, date]:
    tickers = [f"{ex}:{s}" for s in symbols for ex in EXCHANGES]
    r = http.post(TV_SCAN, json={"symbols": {"tickers": tickers},
                                 "columns": ["name", "earnings_release_next_date"]})
    out: dict[str, date] = {}
    for item in r.json().get("data", []):
        name, ts = item["d"]
        if ts and name in symbols and name not in out:
            out[name] = datetime.fromtimestamp(int(ts), UTC).date()
    if not out and symbols:
        raise ValueError("no earnings dates returned")
    return out


def _nasdaq_earnings(symbols: list[str], today: date) -> dict[str, date]:
    wanted = set(symbols)
    out: dict[str, date] = {}
    headers = {"Accept": "application/json", "User-Agent": "Mozilla/5.0"}
    for i in range(10):
        day = today + timedelta(days=i)
        r = http.get(NASDAQ_EARNINGS, params={"date": day.isoformat()}, headers=headers)
        rows = ((r.json() or {}).get("data") or {}).get("rows") or []
        for row in rows:
            sym = str(row.get("symbol", "")).upper()
            if sym in wanted and sym not in out:
                out[sym] = day
    return out


def fetch_earnings_dates(symbols: list[str], today: date) -> dict[str, date]:
    if not symbols:
        return {}
    syms = sorted({s.upper() for s in symbols})
    return first_ok([("tradingview_earnings", lambda: _tv_earnings(syms)),
                     ("nasdaq_earnings", lambda: _nasdaq_earnings(syms, today))])[0]


def _parse_rss(text: str, default_source: str) -> list[dict]:
    root = ET.fromstring(text)
    items = []
    for it in root.iter("item"):
        title = (it.findtext("title") or "").strip()
        pub = it.findtext("pubDate")
        if not title or not pub:
            continue
        try:
            published = parsedate_to_datetime(pub).astimezone(UTC)
        except (TypeError, ValueError):
            continue
        src = it.find("source")
        items.append({"title": title, "link": (it.findtext("link") or "").strip(),
                      "source": (src.text.strip() if src is not None and src.text else default_source),
                      "published": published.isoformat()})
    return items


def fetch_news(symbol: str, market: Market, now: datetime, lookback_days: int) -> list[dict]:
    yahoo_sym = f"{symbol}-USD" if market == "crypto" else symbol.replace(".", "-")
    query = f"{symbol} {'crypto' if market == 'crypto' else 'stock'}"
    sources = (
        ("yahoo_news", YAHOO_RSS, {"s": yahoo_sym, "region": "US", "lang": "en-US"}, "Yahoo Finance"),
        ("google_news", GOOGLE_RSS, {"q": query, "hl": "en-US", "gl": "US", "ceid": "US:en"}, "Google News"),
    )
    last_exc: Exception | None = None
    for name, url, params, label in sources:
        try:
            items = _parse_rss(http.get(url, params=params).text, label)
        except Exception as e:  # noqa: BLE001 - fall through to the next source
            record_failure(name, f"{symbol}: {type(e).__name__}: {e}")
            last_exc = e
            continue
        record_success(name)
        cutoff = now.astimezone(UTC) - timedelta(days=lookback_days)
        recent = [i for i in items if datetime.fromisoformat(i["published"]) >= cutoff]
        return sorted(recent, key=lambda i: i["published"], reverse=True)[:MAX_ITEMS]
    assert last_exc is not None
    raise last_exc


def fetch_sentiment(symbol: str, market: Market) -> dict:
    sym = f"{symbol}.X" if market == "crypto" else symbol
    try:
        msgs = http.get(STOCKTWITS.format(sym=sym)).json().get("messages", [])
    except Exception as e:
        record_failure("stocktwits", f"{symbol}: {type(e).__name__}: {e}")
        raise
    record_success("stocktwits")
    bull = sum(1 for m in msgs if ((m.get("entities") or {}).get("sentiment") or {}).get("basic") == "Bullish")
    bear = sum(1 for m in msgs if ((m.get("entities") or {}).get("sentiment") or {}).get("basic") == "Bearish")
    times = [datetime.fromisoformat(m["created_at"].replace("Z", "+00:00")) for m in msgs if m.get("created_at")]
    span_h = (max(times) - min(times)).total_seconds() / 3600 if len(times) > 1 else 0.0
    return {"bullish": bull, "bearish": bear, "tagged": bull + bear, "messages": len(msgs),
            "msgs_per_hour": round(len(msgs) / max(1 / 60, span_h), 3)}


def _google(query: str) -> list[dict]:
    r = http.get(GOOGLE_RSS, params={"q": query, "hl": "en-US", "gl": "US", "ceid": "US:en"},
                 timeout=8, retries=0)
    return _parse_rss(r.text, "Google News")


def fetch_news_between(symbol: str, market: Market, start: date, end: date, limit: int = 5) -> list[dict]:
    """Google News search restricted to a date window (used to explain big moves)."""
    extra = " crypto" if market == "crypto" else ""
    try:
        items = _google(f'"{symbol}"{extra} after:{start.isoformat()} before:{end.isoformat()}')
    except Exception as e:
        record_failure("google_news_dated", f"{symbol}: {e}")
        raise
    record_success("google_news_dated")
    return sorted(items, key=lambda i: i["published"])[:limit]


_LISTED = re.compile(r"\(([\w .]+?)\s*:\s*([\w .]+?)\)")       # "(NYSE:ACM)", "(DOCU:NASDAQ)"
_US = re.compile(r"NASDAQ|NYSE|AMEX|OTC|CBOE|BATS", re.I)
_MARKET_WORDS = re.compile(r"\b(stocks?|shares?|shareholders?|offering|dilut\w+|registration|downgrade[sd]?|upgrade[sd]?|price target|pt|earnings|dividend|q[1-4]|"
                           r"guidance|analysts?|investors?|underperforms?|outperforms?|revenue|warrants?|notes)\b", re.I)


def mentions_ticker(title: str, symbol: str) -> bool:
    """Whether a headline is about this US stock. "(NASDAQ:ON)", "(ON)" and "$ON" are; a headline that names another listing, like
    "(SWX:ON)" or "(NYSE:XYZ)", is not. The bare upper-case word counts for four letters or more; shorter ones are too often
    something else (BRO: road builders, ROP: a police force, TW: terawatts), so the headline must also talk about a share.
    Lower-case words and parts of names like "E.ON" never count, nor does a bare word in an all-caps headline."""
    sym = re.escape(symbol)
    if re.search(rf"(?:\$|\b(?:NASDAQ\w*|NYSE|AMEX|NYSE ?AMERICAN|OTC)\s*:\s*|\(){sym}(?![A-Za-z0-9])", title):
        return True
    listed = _LISTED.findall(title)
    if any(symbol in pair and _US.match(pair[1 - pair.index(symbol)]) for pair in listed):
        return True
    if listed or not re.search(r"[a-z]", title):
        return False
    bare = re.search(rf"(?<![A-Za-z0-9.:]){sym}(?![A-Za-z0-9])", title)
    return bare is not None and (len(symbol) >= 4 or _MARKET_WORDS.search(title) is not None)


def fetch_dilution_news(symbol: str, now: datetime) -> list[dict]:
    """Share offerings / shelf registrations over the last 30 days (stocks). Google's results include other
    companies' offerings, so only headlines that name the ticker are kept (they can veto the signal)."""
    try:
        items = _google(f'"{symbol}" (offering OR "shelf registration" OR dilution) when:30d')
    except Exception as e:
        record_failure("google_news_dilution", f"{symbol}: {e}")
        raise
    record_success("google_news_dilution")
    cutoff = now.astimezone(UTC) - timedelta(days=30)
    return [i for i in items if datetime.fromisoformat(i["published"]) >= cutoff
            and mentions_ticker(i["title"], symbol)][:MAX_ITEMS]
