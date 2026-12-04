# News check (24h / 48h / 72h / 1 week, all reachable platforms) — design

Date: 2026-12-04 · Status: approved in conversation ("yes start"; cache 10 minutes).

## Why
The user wants one button that gathers what every reachable platform says about a stock or coin over a chosen window,
with the text, to judge a signal or a position.

## Goals
- **Check news** on every signal page, and a **News** page where any stock or coin can be entered. Windows:
  24h · 48h · 72h · 1 week.
- **Sources** (fetched in parallel, ~10 s budget, each best effort): Yahoo Finance RSS, Google News RSS (`when:` window),
  Nasdaq RSS (stocks), Finviz news table (stocks), Benzinga feed, StockTwits messages, Reddit, Hacker News (Algolia),
  Cointelegraph and CoinDesk RSS (crypto).
- **Reddit without an account**: the public search JSON (works from many home connections; refused from cloud
  servers). Optional free Reddit app key (client id + secret, Admin → Settings) switches to the official API. Refused →
  "Reddit unavailable", never an error.
- **Result**: platform (News / Reddit / StockTwits / HN), source, time, title, text excerpt (≤ 400 chars), tags
  (existing keyword tags), link; newest first; duplicates removed (normalised title); platform filter; per-source
  counts and unavailable sources.
- **Relevance**: per-symbol feeds (Yahoo, Nasdaq, Finviz, StockTwits) are trusted; search/general sources keep an item
  only if it names the ticker (upper-case word, `$SYM`, `EXCHANGE:SYM`) or the company/coin name.
- **Cache**: 10 minutes per (market, symbol, window).

## Non-goals
X/Twitter, Seeking Alpha (blocked), paid APIs, storing news history, using these results in vetoes (unchanged).

## Approaches
Server-side aggregation (picked; one request from the page, shared cache, keys stay on the server) vs fetching from the
browser (CORS blocks most feeds).

## Left to the builder
Adapter internals, excerpt cleaning, page layout.
