# Phase 2 · Part 1 — News, sentiment and vetoes — design

Date: 2026-12-03 · Status: approved in conversation ("DA")
Base spec: `docs/superpowers/specs/2026-12-02-trading-signals-app-design.md` §6.6

## Why
The most common avoidable loss for a swing signal is an overnight gap: earnings, a share offering, an
investigation. Before a signal is confirmed, the app checks upcoming earnings, recent news and crowd
sentiment, blocks the dangerous cases and shows the context. Whether vetoes actually help is measured,
not assumed.

## Goals
- Earnings veto (stocks): next earnings within N trading days (default 5) after the signal date → No buy.
- News veto from the last 7 days: stocks — dilution/offering, investigation/fraud; crypto — hack/exploit,
  delisting. Other tags (earnings, guidance, M&A, FDA, upgrade/downgrade) are informational.
- StockTwits sentiment modifier: crowded (≥ 85% bullish and message rate ≥ 3× the stored daily median)
  → −10 points; bearish (< 35% bullish) → −5; never a bonus. Needs ≥ 10 tagged messages; rate check needs
  ≥ 5 days of stored history (otherwise crowding is not flagged).
- Signal detail card "News & sentiment" (earnings date, sentiment bar, headlines with tags); Today table
  icon for "earnings soon" and "vetoed".
- Vetoed signals are tracked like others and Stats shows Vetoed vs Not vetoed.
- Admin settings: earnings veto days, news lookback days, crowding % and rate multiple, bearish %,
  one toggle per veto type.

## Non-goals / anti-goals
- No paid APIs, no AI classification (keyword rules only). No backtest of sentiment (no free history).
- Anti-goal: a failing news/sentiment source must never block or drop a signal — it shows
  "News unavailable" and logs the error.
- Not checking the whole universe: only candidates that would be stored (≤ ~30 per market per run).

## Approach (one sensible way)
A context step in the daily pipeline after scoring, for stored candidates only. Rejected: AI
classification (needs a paid key); whole-universe checks (StockTwits limits, no benefit).

## Design
- Sources (each behind `first_ok` with status + once-per-run failure log):
  - Earnings: TradingView scanner `earnings_release_next_date` (batch, epoch seconds) → Nasdaq
    `api.nasdaq.com/api/calendar/earnings?date=YYYY-MM-DD` scanned over the next 10 calendar days.
  - News: Yahoo RSS `feeds.finance.yahoo.com/rss/2.0/headline?s=SYM` (crypto: `SYM-USD`) → Google News
    RSS `news.google.com/rss/search?q=SYM+stock` (crypto: `SYM+crypto`). Keep items within lookback.
  - Sentiment: `api.stocktwits.com/api/2/streams/symbol/{SYM}.json` (crypto `{SYM}.X`). bullish% over
    tagged messages; rate = messages per hour over the span of the returned messages. Daily rate snapshot
    stored per symbol (table `sentiment_history`), median of the previous 30 snapshots as baseline.
- Keyword tagging: case-insensitive word lists per tag in `defaults.yaml` (`news.tags`), veto tag sets per
  market (`news.veto.stocks`, `news.veto.crypto`).
- Scoring: `breakdown.sentiment` becomes the modifier above; vetoes go into `decide_status(vetoes=...)`.
- Storage: `signals.context_json` = `{earnings_date, earnings_in_days, news: [{title, link, source,
  published, tags}], sentiment: {bullish_pct, tagged, msgs_per_hour, baseline, crowded}, vetoed: bool,
  unavailable: [source names]}`.
- Tracking: outcomes are created for vetoed `no_buy` signals too (flag `vetoed`); plain `no_buy`
  (regime/negative history) stays untracked. `/api/stats` gains `by_veto: {vetoed, not_vetoed}`; overall
  stats exclude vetoed signals so the headline accuracy is unchanged in meaning.
- UI: card on Signal detail; icons in Today table; Stats table "Vetoed vs not vetoed".

## Left to the builder
Exact keyword lists (sensible defaults, editable in YAML), request throttling (≈ 3 req/s), headline count
shown (≤ 10), icon choice.
