# News, Sentiment & Vetoes Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Before storing a signal, check upcoming earnings, recent news and StockTwits sentiment; veto dangerous cases, adjust the score for crowding, show the context, and measure whether vetoes help.

**Architecture:** New providers fetch earnings dates (batch), RSS headlines and StockTwits streams behind `first_ok`. A pure engine module turns them into a `context` dict, a veto list and sentiment points. The pipeline calls it for candidates that would be stored; results go into new `signals` columns. Vetoed signals are tracked and reported separately in stats. The frontend adds a News & sentiment card, Today icons and a Stats table.

**Tech Stack:** existing (Python 3.12, FastAPI, sqlite3, requests, `xml.etree` for RSS; React/TS).

**Spec:** `docs/superpowers/specs/2026-12-03-news-sentiment-vetoes-design.md`

## Global Constraints
- Free sources only; no AI classification; keyword rules from `defaults.yaml`.
- A failing context source never blocks or drops a signal; it adds the source name to `context.unavailable` and logs once per run.
- Only candidates that would be stored are checked.
- Defaults: earnings veto 5 trading days; news lookback 7 days; crowded = bullish ≥ 0.85 and rate ≥ 3× baseline → −10; bearish < 0.35 → −5; min 10 tagged messages; baseline needs ≥ 5 stored days; no positive bonus.
- Veto tags: stocks `dilution`, `investigation`; crypto `hack`, `delisting`.
- Overall stats exclude vetoed signals; `by_veto` shows both groups.
- Tests never touch the network.

## Review Focus
1. **A symbol with no StockTwits stream (404) or an RSS feed with zero items** → no veto, no crash, context marks the source unavailable/empty. → tests in Task 1.
2. **Earnings date missing, or already in the past** → no earnings veto. → test in Task 2.
3. **Keyword false positives** ("no plans for an offering", "lawsuit dismissed") → still vetoed (keyword rules), but the veto reason quotes the headline so the user can judge. → test in Task 2.
4. **Existing Phase-1 database** without the new columns → migrated on start; old signals with no context render. → tests in Task 3 and Task 4.
5. **StockTwits 429 midway through the shortlist** → remaining symbols get `unavailable: ["stocktwits"]`, run finishes. → test in Task 3.

---

### Task 1: Context providers

**Files:** Create `backend/app/providers/context.py`; Test `backend/tests/providers/test_context.py` (fixtures already recorded: `tv_earnings.json`, `nasdaq_earnings.json`, `yahoo_rss_nvda.xml`, `google_rss_nvda.xml`, `stocktwits_nvda.json`, `stocktwits_btc.json`).

**Interfaces — Produces:**
- `fetch_earnings_dates(symbols: list[str], today: date) -> dict[str, date]` — TradingView POST `scanner.tradingview.com/america/scan` with `{"symbols":{"tickers":[...]}, "columns":["name","earnings_release_next_date"]}`, tickers built as `"NASDAQ:SYM"`, `"NYSE:SYM"`, `"AMEX:SYM"` (all three per symbol; keep the first non-null); epoch seconds → UTC date. Fallback `"nasdaq"`: GET `api.nasdaq.com/api/calendar/earnings?date=YYYY-MM-DD` for each of the next 10 calendar days (UA + `Accept: application/json`), rows `symbol`. Symbols with no date are omitted.
- `fetch_news(symbol: str, market: Market, now: datetime, lookback_days: int) -> list[dict]` — Yahoo RSS (`SYM`, crypto `SYM-USD`) → Google News RSS (`SYM stock` / `SYM crypto`); items `{title, link, source, published (ISO UTC)}` with `published >= now - lookback`, newest first, max 20. Empty feed is a valid (empty) result for the *last* source; use `first_ok` only across exceptions — implement as: try Yahoo; on exception try Google; record status.
- `fetch_sentiment(symbol: str, market: Market) -> dict` — StockTwits `api.stocktwits.com/api/2/streams/symbol/{SYM}.json` (crypto `{SYM}.X`) → `{bullish: int, bearish: int, tagged: int, messages: int, msgs_per_hour: float}`; `msgs_per_hour = messages / max(1, span_hours)` from first/last `created_at`. Raises on HTTP error (caller handles).

- [ ] **Step 1: Failing tests** — `test_earnings_from_tradingview` (fixture → NVDA, AAPL dates are `date` objects in 2027); `test_earnings_fallback_nasdaq` (TV 500 → nasdaq fixture served for every date; "RY" present); `test_news_yahoo_parses_and_filters_lookback` (now = newest item + 1 day, lookback 7 → ≥ 1 item, all within window, keys exact); `test_news_falls_back_to_google`; `test_news_empty_feed_is_empty_list` (Review Focus 1: RSS with no items → `[]`); `test_sentiment_counts` (NVDA fixture → tagged == bullish + bearish, messages == 30, msgs_per_hour > 0); `test_sentiment_crypto_uses_dot_x` (request URL ends with `BTC.X.json`); `test_sentiment_404_raises` (Review Focus 1).
- [ ] **Step 2:** `uv run pytest -q tests/providers/test_context.py` → FAIL. **Step 3:** Implement. **Step 4:** Full suite PASS.
- [ ] **Step 5:** Commit `feat(providers): earnings, news and StockTwits providers`.

---

### Task 2: Context engine + settings

**Files:** Create `backend/app/engine/context.py`; Modify `backend/app/defaults.yaml`, `backend/app/settings_schema.py`, `backend/app/engine/scoring.py`; Test `backend/tests/engine/test_context.py`, addition to `backend/tests/engine/test_scoring.py`.

**Interfaces — Produces:**
- `defaults.yaml`:
  ```yaml
  news:
    lookback_days: 7
    earnings_veto_days: 5
    veto_enabled: {earnings: true, dilution: true, investigation: true, hack: true, delisting: true}
    veto: {stocks: [dilution, investigation], crypto: [hack, delisting]}
    tags:
      earnings: [earnings, quarterly results, eps]
      guidance: [guidance, outlook, forecast]
      ma: [acquire, acquisition, merger, buyout, takeover]
      fda: [fda, approval, clinical trial]
      upgrade: [upgrade, raises price target, outperform]
      downgrade: [downgrade, cuts price target, underperform]
      dilution: [offering, dilution, convertible notes, share sale, atm program]
      investigation: [investigation, subpoena, sec probe, fraud, class action, lawsuit, short report]
      hack: [hack, hacked, exploit, exploited, drained, stolen funds]
      delisting: [delist, delisting, delisted]
  sentiment:
    crowded_bullish: 0.85
    crowded_rate_mult: 3.0
    bearish_below: 0.35
    min_tagged: 10
    min_history_days: 5
    crowded_points: -10
    bearish_points: -5
  ```
- `tag_headline(title: str, market: Market) -> list[str]` — whole-word/phrase, case-insensitive match against `news.tags`; returns tag names in YAML order.
- `trading_days_until(start: date, target: date, market: Market) -> int` — number of NYSE sessions strictly after `start` up to and including `target` (crypto: calendar days); negative/zero if `target <= start`.
- `sentiment_points(s: dict | None, baseline: float | None, history_days: int) -> tuple[float, bool, str]` → `(points, crowded, label)`; label one of `"crowded"`, `"bearish"`, `"neutral"`, `"unavailable"`, `"too few messages"`.
- `build_context(c: Candidate, earnings: date | None, news: list[dict] | None, sentiment: dict | None, baseline: float | None, history_days: int, unavailable: list[str]) -> tuple[dict, list[str], float]` → `(context, vetoes, points)`; context keys exactly as the spec (`earnings_date` ISO or null, `earnings_in_days`, `news` with `tags`, `sentiment` incl. `label`, `vetoed`, `unavailable`). Veto reasons: `f"Earnings on {Mon D} (in {n} trading days)"` when `0 < n <= earnings_veto_days`; `f"News: {tag} — \"{title}\""` for the newest headline per veto tag of that market (if that veto is enabled).
- `score_signal(..., sentiment: float = 0.0)` — `breakdown["sentiment"] = sentiment`.
- Settings schema (group "News & sentiment"): `news.lookback_days` (int 1–30), `news.earnings_veto_days` (int 0–20), `news.veto_enabled.<5 keys>` (bool), `sentiment.crowded_bullish` (0.5–1), `sentiment.crowded_rate_mult` (1–20), `sentiment.bearish_below` (0–0.5).

- [ ] **Step 1: Failing tests** — `test_tag_headline` ("Company announces $500M share offering" → contains `dilution`; "Shares rise on strong quarterly results" → `earnings`; "Exchange hacked, funds drained" (crypto) → `hack`; "Hackathon winners" → no `hack`); `test_trading_days_until_skips_weekend` (Fri 2026-12-04 → Wed 2026-12-09 = 3); `test_earnings_veto_window` (Review Focus 2: in 3 days → veto reason starts "Earnings on Dec 9"; in 6 days → no veto; earnings yesterday → no veto; None → no veto); `test_news_veto_quotes_headline` (Review Focus 3: "Company says no plans for an offering" → veto reason contains that title); `test_crypto_does_not_veto_dilution`; `test_veto_toggle_disables` (`set_overrides({"news.veto_enabled.dilution": False})` → no veto); `test_sentiment_points` (crowded: 90% of 20 tagged, rate 3.5× baseline, history 6 → (-10, True, "crowded"); history 3 → not crowded; 30% → (-5, False, "bearish"); 8 tagged → (0, False, "too few messages"); None → (0, False, "unavailable")); `test_score_includes_sentiment` (sentiment −10 → score 10 lower, breakdown sentiment −10).
- [ ] **Step 2:** Run → FAIL. **Step 3:** Implement. **Step 4:** Full suite PASS (schema test that every key exists in defaults still passes).
- [ ] **Step 5:** Commit `feat(engine): news/earnings/sentiment context and vetoes`.

---

### Task 3: Storage, pipeline integration, veto stats

**Files:** Modify `backend/app/db.py`, `backend/app/engine/pipeline.py`, `backend/app/api.py`, `backend/app/models.py`; Test `backend/tests/test_db.py`, `backend/tests/engine/test_pipeline.py`, `backend/tests/test_api.py`.

**Interfaces:**
- `models.Signal` gains `context: dict | None = None` and `vetoed: bool = False` (defaults keep existing constructors valid).
- DB: `signals.context_json TEXT`, `signals.vetoed INTEGER DEFAULT 0`; table `sentiment_history(market, symbol, day, msgs_per_hour, PRIMARY KEY(market, symbol, day))`. `connect()` adds missing columns with `ALTER TABLE` (check `PRAGMA table_info(signals)`). `upsert_signal` writes both; creates an outcome when status ∈ TRACKED **or** `vetoed`. `_signal_row` returns `context` (parsed) and `vetoed` (bool). `add_sentiment_snapshot(conn, market, symbol, day, rate)`, `sentiment_baseline(conn, market, symbol, before: date) -> tuple[float | None, int]` (median of the last 30 days before `before`, count). `closed_outcomes` returns `vetoed`.
- Pipeline: collect stored-candidate list first (status not None with `vetoes=[]`), then for that list: one `fetch_earnings_dates` call (stocks only), per symbol `fetch_news` and `fetch_sentiment` (throttle 0.3 s; any exception → add source to `unavailable`; on a 429 from StockTwits stop calling it for the rest of the run), store snapshot, `build_context`, re-score with sentiment points, `decide_status(score, odds, regime, vetoes)`, `Signal(..., context=ctx, vetoed=bool(vetoes))`. Context fetch functions are injectable via `Context` fields `fetch_earnings`, `fetch_news`, `fetch_sentiment` (defaults = Task 1 functions).
- `/api/stats`: `overall`, `by_setup`, `by_market`, `by_zone`, `by_status`, `equity` use non-vetoed rows only; new `by_veto: {"vetoed": Agg, "not_vetoed": Agg}`.

- [ ] **Step 1: Failing tests** — `test_migration_adds_columns_to_phase1_db` (Review Focus 4: create a DB with the old `signals` schema, insert a row, `connect()` → columns exist, `get_signal` returns `context is None`, `vetoed is False`); `test_vetoed_no_buy_is_tracked` (status no_buy + vetoed → outcome pending; plain no_buy → none); `test_sentiment_baseline_median`; `test_pipeline_applies_earnings_veto_and_context` (fake fetchers: BRK earnings in 2 trading days, news with one headline, sentiment 60% → stored BRK signal is `no_buy`, `vetoed`, reason starts "Earnings on", `context.news[0].title` set); `test_pipeline_context_sources_down_do_not_block` (all three fetchers raise → signal stored with original status, `context.unavailable == ["earnings","news","stocktwits"]`); `test_pipeline_stocktwits_429_stops_calls` (Review Focus 5: first call raises HTTPError 429 → fetch_sentiment called once only; run ok); `test_stats_by_veto_and_overall_excludes_vetoed`.
- [ ] **Step 2:** Run → FAIL. **Step 3:** Implement. **Step 4:** Full suite PASS.
- [ ] **Step 5:** Commit `feat: store signal context, vetoes and veto stats`.

---

### Task 4: Frontend

**Files:** Create `frontend/src/components/NewsCard.tsx`; Modify `src/lib/types.ts`, `src/components/SignalsTable.tsx`, `src/pages/SignalDetail.tsx`, `src/pages/Stats.tsx`; Test `src/components/NewsCard.test.tsx`.

**Interfaces:** types `SignalContext { earnings_date: string|null; earnings_in_days: number|null; news: {title; link; source; published; tags: string[]}[]; sentiment: {bullish_pct: number|null; tagged: number; msgs_per_hour: number|null; baseline: number|null; crowded: boolean; label: string} | null; vetoed: boolean; unavailable: string[] }`; `Signal.context: SignalContext | null`, `Signal.vetoed: boolean`; `Stats.by_veto`.
- NewsCard: title "News & sentiment"; earnings line ("Earnings Dec 9 · in 3 trading days", amber when ≤ veto window, "No upcoming earnings found" otherwise, hidden for crypto); sentiment bar (bullish % green / bearish red, label badge: Crowded=red, Bearish=amber, Neutral, Too few messages, Unavailable); up to 10 headlines (link opens new tab, source + relative date, tag chips; veto tags red); "News unavailable" note when `unavailable` non-empty; card renders "No context recorded for this signal" when `context` is null (Review Focus 4).
- SignalsTable: after the symbol, a small calendar icon (amber) with title "Earnings in N trading days" when `earnings_in_days` ≤ 10, and a shield icon (red) with title "Vetoed" when `vetoed`.
- Stats: a "Vetoed vs not vetoed" breakdown table using `by_veto` with labels "Vetoed (would have)" / "Not vetoed".

- [ ] **Step 1: Failing test** — NewsCard renders a crowded label "Crowded", a veto-tag chip, the earnings line "in 3 trading days", and the null-context message.
- [ ] **Step 2:** `npm test` → FAIL. **Step 3:** Implement. **Step 4:** `npm test`, `npm run build` PASS.
- [ ] **Step 5:** Commit `feat(frontend): news & sentiment card, veto icons, veto stats`.

---

### Task 5: Demo, README, end-to-end
**Files:** Modify `backend/scripts/seed_demo.py` (fabricated context for demo signals: one vetoed by earnings, one crowded), `README.md` (section "News, sentiment & vetoes"), `backend/tests/test_seed_demo.py` (assert at least one vetoed signal with context).
- [ ] **Step 1:** Failing seed assertion → implement → PASS.
- [ ] **Step 2:** README section.
- [ ] **Step 3:** Demo server + Playwright screenshots of Today, Signal detail (vetoed and crowded), Stats at 1440×900 and 390×844; fix layout issues.
- [ ] **Step 4:** Live smoke: `TV2_UNIVERSE_LIMIT=60` stocks run against real sources; confirm context populated on stored signals and sources listed in Admin → Sources.
- [ ] **Step 5:** Full suites (`pytest`, `ruff`, `npm test`, `npm run build`); commit `docs: news & sentiment`; push.
