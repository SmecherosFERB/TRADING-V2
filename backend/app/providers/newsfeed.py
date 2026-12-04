"""News check: what every reachable platform says about one symbol over a window (24h … 1 week).

Each adapter returns normalised items {platform, source, title, text, url, published, author}. Per-symbol feeds
(Yahoo, Nasdaq, Finviz, StockTwits) are trusted; search and general feeds keep an item only if it names the ticker or
the company/coin. Results are deduplicated, newest first, and cached for 10 minutes. Nothing about the user is sent;
Reddit credentials (optional) go only to reddit.com.
"""
from __future__ import annotations

import html
import re
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor, wait
from datetime import UTC, datetime, timedelta
from urllib.parse import urljoin
from zoneinfo import ZoneInfo

from app.config import get_param
from app.engine.context import tag_headline
from app.providers import http
from app.providers.base import record_failure, record_success
from app.providers.context import GOOGLE_RSS, YAHOO_RSS, _parse_rss

TTL = 600  # seconds
BUDGET = 10.0
TIMEOUT = 6
EXCERPT = 400
UA = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/124 Safari/537.36"}
REDDIT_UA = {"User-Agent": "TRADING-V2/1.0 (personal research app)"}
FINANCE_SUBS = "stocks+investing+wallstreetbets+StockMarket+options+pennystocks+CryptoCurrency"
NY = ZoneInfo("America/New_York")
CACHE: dict[tuple, tuple[float, dict]] = {}
NAMES: dict[tuple, tuple[float, str | None]] = {}  # company/coin names, 24 h
TOKEN: dict[str, tuple[float, str]] = {}  # Reddit app token until it expires

Item = dict
Adapter = Callable[[str, str, datetime], list[Item]]


def _clean(text: str | None) -> str:
    t = re.sub(r"<[^>]+>", " ", html.unescape(text or ""))
    t = " ".join(t.split())
    return t if len(t) <= EXCERPT else t[: EXCERPT - 1].rstrip() + "…"


def _item(platform: str, source: str, title: str, url: str, published: datetime, text: str = "",
          author: str | None = None, base_url: str | None = None) -> Item:
    if base_url and url and not url.startswith(("http://", "https://")):
        url = urljoin(base_url, url)
    return {"platform": platform, "source": source, "title": _clean(title)[:300], "text": _clean(text), "url": url,
            "published": published.astimezone(UTC).isoformat(), "author": author}


def _rss(url: str, params: dict | None, default_source: str, name: str) -> list[Item]:
    try:
        r = http.get(url, params=params, headers=UA, timeout=TIMEOUT, retries=0)
        rows = _parse_rss(r.text, default_source)
    except Exception as e:
        record_failure(name, str(e))
        raise
    record_success(name)
    out = []
    for x in rows:
        title = x["title"]
        if x["source"] and title.endswith(f" - {x['source']}"):  # Google News appends " - Publisher"
            title = title[: -len(x["source"]) - 3]
        out.append(_item("news", x["source"], title, x["link"], datetime.fromisoformat(x["published"])))
    return out


# ---- adapters ---------------------------------------------------------------------------------
def yahoo_news(symbol: str, market: str, since: datetime) -> list[Item]:
    ysym = f"{symbol}-USD" if market == "crypto" else symbol.replace(".", "-")
    return _rss(YAHOO_RSS, {"s": ysym, "region": "US", "lang": "en-US"}, "Yahoo Finance", "news_yahoo")


def _window_days(since: datetime) -> int:
    """Whole days of the requested window (24h → 1); the seconds that pass before the call don't add a day."""
    return max(1, round((datetime.now(UTC) - since).total_seconds() / 86400))


def google_news(symbol: str, market: str, since: datetime, name: str | None = None) -> list[Item]:
    days = _window_days(since)
    subject = f'"{name}"' if name else f'"{symbol}"'
    q = f"{subject} {'crypto' if market == 'crypto' else 'stock'} when:{days}d"
    return _rss(GOOGLE_RSS, {"q": q, "hl": "en-US", "gl": "US", "ceid": "US:en"}, "Google News", "news_google")


def nasdaq_news(symbol: str, market: str, since: datetime) -> list[Item]:
    return _rss("https://www.nasdaq.com/feed/rssoutbound", {"symbol": symbol}, "Nasdaq", "news_nasdaq")


def benzinga_news(symbol: str, market: str, since: datetime) -> list[Item]:
    return _rss("https://www.benzinga.com/feed", None, "Benzinga", "news_benzinga")


def cointelegraph_news(symbol: str, market: str, since: datetime) -> list[Item]:
    return _rss("https://cointelegraph.com/rss", None, "Cointelegraph", "news_cointelegraph")


def coindesk_news(symbol: str, market: str, since: datetime) -> list[Item]:
    return _rss("https://www.coindesk.com/arc/outboundfeeds/rss/", None, "CoinDesk", "news_coindesk")


_FINVIZ_ROW = re.compile(r'<tr class="cursor-pointer[^>]*>\s*<td[^>]*>\s*([^<]+?)\s*</td>.*?'
                         r'<a class="tab-link-news" href="([^"]+)"[^>]*>\s*(.*?)\s*</a>.*?<span>\(([^)]*)\)</span>', re.S)


def finviz_news(symbol: str, market: str, since: datetime) -> list[Item]:
    try:
        r = http.get("https://finviz.com/quote.ashx", params={"t": symbol.replace(".", "-")}, headers=UA,
                     timeout=TIMEOUT, retries=0)
        if 'id="news-table"' not in r.text:
            raise ValueError("no news table")
        rows = _FINVIZ_ROW.findall(r.text)
        if not rows and "<tr" in r.text.split('id="news-table"', 1)[1]:
            raise ValueError("news table layout changed")
        out, day = [], None
        for when, url, title, source in rows:  # parsed before success is recorded: a format change is a failure
            parts = when.strip().split()
            if len(parts) == 2:
                day = datetime.now(NY).date() if parts[0] == "Today" else datetime.strptime(parts[0], "%b-%d-%y").date()
                clock = parts[1]
            else:
                clock = parts[0]
            if day is None:
                continue
            t = datetime.strptime(clock, "%I:%M%p").time()
            out.append(_item("news", source.strip() or "Finviz", title, url, datetime.combine(day, t, tzinfo=NY),
                             base_url="https://finviz.com/"))
    except Exception as e:
        record_failure("news_finviz", f"{symbol}: {e}")
        raise
    record_success("news_finviz")
    return out


def stocktwits_posts(symbol: str, market: str, since: datetime) -> list[Item]:
    sym = f"{symbol}.X" if market == "crypto" else symbol
    try:
        r = http.get(f"https://api.stocktwits.com/api/2/streams/symbol/{sym}.json", headers=UA, timeout=TIMEOUT,
                     retries=0)
        msgs = r.json()["messages"]
    except Exception as e:
        record_failure("news_stocktwits", f"{symbol}: {e}")
        raise
    record_success("news_stocktwits")
    out = []
    for m in msgs:
        user = (m.get("user") or {}).get("username") or "stocktwits"
        body = m.get("body") or ""
        when = datetime.fromisoformat(str(m["created_at"]).replace("Z", "+00:00"))
        out.append(_item("stocktwits", "StockTwits", body[:140], f"https://stocktwits.com/{user}/message/{m['id']}",
                         when, body, user))
    return out


def _reddit_token() -> str | None:
    cid, secret = get_param("reddit.client_id"), get_param("reddit.client_secret")
    if not cid or not secret:
        return None
    hit = TOKEN.get(cid)
    if hit and hit[0] > time.monotonic():
        return hit[1]
    r = http.post("https://www.reddit.com/api/v1/access_token", data={"grant_type": "client_credentials"},
                  auth=(cid, secret), headers=REDDIT_UA, timeout=4, retries=0)
    body = r.json()
    TOKEN[cid] = (time.monotonic() + float(body.get("expires_in", 3600)) - 60, body["access_token"])
    return body["access_token"]


def reddit_posts(symbol: str, market: str, since: datetime, name: str | None = None) -> list[Item]:
    span = "day" if _window_days(since) <= 1 else "week"
    short = market == "stocks" and len(symbol) < 4  # "ON", "ALL": the bare ticker matches everything
    q = (f'"${symbol}"' if short else f'"{symbol}" OR "${symbol}"') + (f' OR "{name}"' if name else "")
    params = {"q": q, "sort": "new", "t": span, "limit": 50, "raw_json": 1}
    path = "/search"
    if short:
        path = f"/r/{FINANCE_SUBS}/search"
        params["restrict_sr"] = 1
    try:
        token = _reddit_token()
        if token:
            r = http.get(f"https://oauth.reddit.com{path}", params=params,
                         headers={**REDDIT_UA, "Authorization": f"bearer {token}"}, timeout=TIMEOUT, retries=0)
        else:
            r = http.get(f"https://www.reddit.com{path}.json", params=params, headers=REDDIT_UA, timeout=TIMEOUT,
                         retries=0)
        children = r.json()["data"]["children"]
    except Exception as e:
        record_failure("news_reddit", f"{symbol}: {e}")
        raise
    record_success("news_reddit")
    out = []
    for c in children:
        d = c["data"]
        out.append(_item("reddit", f"r/{d.get('subreddit')}", d.get("title") or "",
                         "https://www.reddit.com" + d.get("permalink", ""),
                         datetime.fromtimestamp(float(d["created_utc"]), UTC), d.get("selftext") or "",
                         d.get("author")))
    return out


def hn_posts(symbol: str, market: str, since: datetime, name: str | None = None) -> list[Item]:
    if not name and len(symbol) < 4:
        return []  # a 2–3 letter ticker alone ("ON") returns only noise
    params = {"query": name or symbol, "tags": "story", "hitsPerPage": 30,
              "numericFilters": f"created_at_i>{int(since.timestamp())}"}
    try:
        r = http.get("https://hn.algolia.com/api/v1/search_by_date", params=params, headers=UA, timeout=TIMEOUT,
                     retries=0)
        hits = r.json()["hits"]
    except Exception as e:
        record_failure("news_hn", f"{symbol}: {e}")
        raise
    record_success("news_hn")
    return [_item("hn", "Hacker News", h.get("title") or "",
                  h.get("url") or f"https://news.ycombinator.com/item?id={h['objectID']}",
                  datetime.fromtimestamp(int(h["created_at_i"]), UTC), h.get("story_text") or "", h.get("author"))
            for h in hits if h.get("title")]


def default_adapters(market: str, name: str | None) -> list[tuple[str, str, Adapter, bool]]:
    """(name, platform, adapter, trusted). Trusted adapters are per-symbol feeds."""
    def bind(fn):
        return lambda s, m, since: fn(s, m, since, name=name)

    common = [("Yahoo Finance", "news", yahoo_news, True), ("Google News", "news", bind(google_news), False),
              ("StockTwits", "stocktwits", stocktwits_posts, True), ("Reddit", "reddit", bind(reddit_posts), False),
              ("Hacker News", "hn", bind(hn_posts), False)]
    if market == "crypto":
        return common + [("Cointelegraph", "news", cointelegraph_news, False), ("CoinDesk", "news", coindesk_news, False)]
    return common + [("Nasdaq", "news", nasdaq_news, True), ("Finviz", "news", finviz_news, True),
                     ("Benzinga", "news", benzinga_news, False)]


# ---- relevance, names ----------------------------------------------------------------------
COMMON_WORDS = {"A", "I", "IT", "ON", "ALL", "ARE", "CAN", "NOW", "ONE", "FOR", "ANY", "BIG", "OUT", "SEE", "NEW",
                "OPEN", "GOOD", "BEST", "LOVE", "FAST", "REAL", "TRUE", "CASH", "PLAY", "HOPE", "GO", "SO", "AN",
                "AS", "AT", "BE", "BY", "DO", "IF", "IN", "IS", "NO", "OF", "OR", "TO", "UP", "US", "WE", "ME",
                "MY", "HE", "AI", "EV", "TV", "CEO", "ETF", "IPO", "USA", "API"}

_SUFFIX = re.compile(r"[,.]?\s+(inc|incorporated|corp|corporation|co|company|ltd|limited|plc|holdings?|group|"
                     r"class [a-z]|n\.?v|s\.?a|ag|se)\.?$", re.I)


def short_name(name: str | None) -> str | None:
    if not name:
        return None
    n = re.sub(r"^the\s+", "", name.strip(), flags=re.I)
    for _ in range(3):
        n = _SUFFIX.sub("", n).strip()
    return n if len(n) >= 4 else None


def relevant(item: Item, symbol: str, name: str | None, market: str = "stocks") -> bool:
    text = f"{item['title']} {item['text']}"
    sym = re.escape(symbol)
    if re.search(rf"(?:\$|\b(?:NASDAQ|NYSE|AMEX|NYSE ?AMERICAN|OTC)\s*:\s*){sym}(?![A-Za-z0-9])", text):
        return True
    if re.search(rf"\({sym}\)", text):
        return True
    if (len(symbol) >= 3 and symbol not in COMMON_WORDS
            and re.search(rf"(?<![A-Za-z0-9.$]){sym}(?![A-Za-z0-9])", text)):
        return True
    sn = short_name(name)
    if not sn:
        return False
    if market == "crypto":  # coin names are often written in lowercase ("bitcoin")
        return bool(re.search(rf"(?<![A-Za-z0-9]){re.escape(sn)}(?![A-Za-z0-9])", text, re.I))
    # stocks: the usual casings only — "Nvidia", "NVIDIA", "APPLE" match; "price target" is not Target
    forms = {sn, sn.upper(), sn.capitalize(), sn.title()}
    return any(re.search(rf"(?<![A-Za-z0-9]){re.escape(f)}(?![A-Za-z0-9])", text) for f in forms)


def lookup_name(symbol: str, market: str) -> str | None:
    """Company / coin name for relevance matching (best effort, never raises)."""
    try:
        if market == "crypto":
            r = http.get("https://api.coingecko.com/api/v3/search", params={"query": symbol}, headers=UA,
                         timeout=4, retries=0)
            coins = [c for c in r.json().get("coins", []) if str(c.get("symbol", "")).upper() == symbol.upper()]
            return coins[0]["name"] if coins else None
        r = http.post("https://scanner.tradingview.com/america/scan", json={
            "symbols": {"tickers": [f"{ex}:{symbol}" for ex in ("NASDAQ", "NYSE", "AMEX")]},
            "columns": ["description"]}, headers=UA, timeout=4, retries=0)
        rows = r.json().get("data") or []
        return rows[0]["d"][0] if rows else None
    except Exception:  # noqa: BLE001
        return None


def _norm(title: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", title.lower())[:80]


_LOOKUP = object()


def check_news(symbol: str, market: str, hours: int, now: datetime | None = None,
               adapters: list[tuple[str, str, Adapter, bool]] | None = None, name=_LOOKUP) -> dict:
    symbol = symbol.upper()
    key = (market, symbol, hours)
    hit = CACHE.get(key)
    if hit and hit[0] > time.monotonic():
        return {**hit[1], "cached": True}
    now = now or datetime.now(UTC)
    since = now - timedelta(hours=hours)
    if name is _LOOKUP:
        nk = (market, symbol)
        cached_name = NAMES.get(nk)
        if cached_name and cached_name[0] > time.monotonic():
            name = cached_name[1]
        else:
            name = lookup_name(symbol, market)
            NAMES[nk] = (time.monotonic() + 86400, name)
    adapters = adapters if adapters is not None else default_adapters(market, short_name(name))
    pool = ThreadPoolExecutor(max_workers=max(1, len(adapters)))
    futs = {pool.submit(fn, symbol, market, since): (nm, platform, trusted) for nm, platform, fn, trusted in adapters}
    wait(list(futs), timeout=BUDGET)
    pool.shutdown(wait=False, cancel_futures=True)
    sources, items, seen = [], [], {}
    for f, (nm, platform, trusted) in futs.items():
        if not f.done():
            sources.append({"name": nm, "platform": platform, "status": "unavailable", "count": 0,
                            "error": "no answer within 10 s"})
            continue
        if f.exception() is not None:
            sources.append({"name": nm, "platform": platform, "status": "unavailable", "count": 0,
                            "error": str(f.exception())[:200]})
            continue
        count = 0
        for it in f.result():
            try:
                if datetime.fromisoformat(it["published"]) < since:
                    continue
            except (TypeError, ValueError):
                continue
            if not str(it.get("url") or "").startswith(("http://", "https://")):
                continue  # only web links reach the browser
            if not trusted and not relevant(it, symbol, name, market):
                continue
            count += 1  # found by this source, even if another source had it first
            k = _norm(it["title"]) or it["url"]  # posts without a title (images) are told apart by their link
            if k in seen:
                dup = seen[k]
                if it["source"] != dup["source"] and it["source"] not in dup["also_in"]:
                    dup["also_in"].append(it["source"])
                continue
            entry = {**it, "tags": tag_headline(it["title"], market), "also_in": []}
            seen[k] = entry
            items.append(entry)
        sources.append({"name": nm, "platform": platform, "status": "ok", "count": count, "error": None})
    items.sort(key=lambda i: i["published"], reverse=True)
    result = {"symbol": symbol, "market": market, "hours": hours, "name": name, "items": items, "sources": sources,
              "fetched_at": now.isoformat(), "cached": False}
    now_m = time.monotonic()
    for k in [k for k, (exp, _) in CACHE.items() if exp <= now_m]:
        CACHE.pop(k, None)
    if any(s["status"] == "ok" for s in sources):  # a total failure (e.g. network outage) is not cached
        CACHE[key] = (now_m + TTL, result)
    return result
