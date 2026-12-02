# Catalysts, Insiders, Market Levels & Rule Experiments Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Explain big moves with dated news, catch dilution over 30 days, add insider trades, a user catalyst calendar with vetoes, market levels/VWAP in the export, and optional pullback rules with a measured comparison.

**Architecture:** New provider functions in `providers/context.py` (dated Google News, dilution query) and `providers/enrich.py` (insiders, intraday); a `events` table + API; context engine gains event vetoes and per-tag look-back; export gains sections; pullback detector gains optional filters; a CLI compares variants.

**Tech Stack:** existing.

**Spec:** `docs/superpowers/specs/2026-12-03-catalysts-insiders-rules-design.md`

## Global Constraints
- Defaults keep current trading behaviour (new pullback rules off).
- `news.dilution_lookback_days: 30`, `news.event_veto_days: 5`; event veto window includes the signal day.
- Export stays within its ~10 s budget; every new fetch is best-effort, injectable, offline in tests.

## Review Focus
1. **Event added for a symbol after its signal was stored** → shows on the Signal page/export; veto applies only to future runs (no retroactive status change). → Task 3 test.
2. **Event date in the past / far future** → not a veto; past events hidden from "upcoming". → Task 3 test.
3. **Google News returns unrelated headlines for short tickers (ON, ALL)** → headlines are shown but only veto when tagged; big-move headlines labelled "search results, may be unrelated". → Task 1 test.
4. **Insider API changes shape / empty** → "unavailable", no crash. → Task 2 test.
5. **Enabling a pullback rule changes setup stats** → stats marked stale (setup keys already in STATS_PREFIXES). → Task 5 test.

---

### Task 1: Dated news for big moves + 30-day dilution
**Files:** `backend/app/providers/context.py`, `backend/app/providers/enrich.py`, `backend/app/engine/context.py`, `backend/app/engine/pipeline.py`, `backend/app/defaults.yaml`, `backend/app/settings_schema.py`, `backend/app/export.py`; tests `tests/providers/test_context.py`, `tests/providers/test_enrich.py`, `tests/engine/test_context.py`, `tests/engine/test_pipeline.py`, `tests/test_export.py` (fixture `google_rss_dated.xml` recorded).
**Interfaces:** `fetch_news_between(symbol, market, start: date, end: date, limit=5) -> list[dict]` (Google News `q="SYM" after:start before:end`); `fetch_dilution_news(symbol, now) -> list[dict]` (Google `SYM (offering OR "shelf registration" OR dilution) when:30d`); `big_moves(..., fetch_dated=None)` fills `headlines` from news then dated search (within the enrichment pool/budget); `build_context` uses per-tag look-back: dilution 30 days, others `news.lookback_days`, measured from `published` vs signal date; Context field `fetch_dilution_news`; tag list `dilution` gains `shelf registration, shelf filing, s-3`.
**Tests:** dated query string; big moves get dated headlines labelled "search results"; a dilution headline 20 days old vetoes, a downgrade 20 days old does not; pipeline merges dilution news; export shows dated headlines.
**Commit:** `feat: dated news for big moves; 30-day dilution look-back`.

### Task 2: Insider transactions
**Files:** `providers/enrich.py`, `export.py`, `api.py` (`GET /api/signals/{id}/insiders`), frontend `components/InsidersCard.tsx`, `pages/SignalDetail.tsx`, `lib/api.ts`, `lib/types.ts`; tests `test_enrich.py` (fixture `nasdaq_insiders.json`), `test_export.py`, `test_api.py`, `InsidersCard.test.tsx`.
**Interfaces:** `fetch_insiders(symbol) -> {"summary": {"buys_3m","sells_3m","buys_12m","sells_12m","net_shares_3m","net_shares_12m"}, "trades": [{"insider","relation","date","type","shares","price"}]}` (≤ 10 trades); enrichment adds `insiders`; endpoint returns it or 503 `"Insider data unavailable"`; crypto → 404.
**Tests:** parse fixture; shape change → raises → "unavailable" (Review Focus 4); export section lines; card renders summary + rows.
**Commit:** `feat: insider transactions`.

### Task 3: Catalyst calendar
**Files:** `db.py` (`events` table: id, market, symbol, day, kind, note, block, created_at), `api.py` (`GET /api/events?symbol=&market=&upcoming=1`, `POST /api/events`, `DELETE /api/events/{id}`), `engine/context.py` (event vetoes), `engine/pipeline.py` (load events for shortlist), `export.py`, frontend `components/EventsCard.tsx` (Signal page: upcoming events + add form), `pages/Settings.tsx` (Catalyst calendar section: all upcoming events, add/delete); tests `test_db.py`, `test_api.py`, `test_context.py`, `test_pipeline.py`, `test_export.py`, `EventsCard.test.tsx`.
**Interfaces:** `db.add_event(conn, market, symbol, day, kind, note, block) -> int`, `db.list_events(conn, symbol=None, market=None, start=None, end=None)`, `db.delete_event(conn, id)`; `build_context(..., events: list[dict] | None = None)` adds veto `f"Event: {kind} — {note} on {Mon D} ({today|in N trading days})"` when block and `0 <= N <= news.event_veto_days`, and `context["events"]` (upcoming within 60 days); validation: kind ∈ {clinical, conference, regulatory, other}, symbol uppercase, note ≤ 200 chars.
**Tests:** CRUD + validation; veto window incl. signal day; past/far events not vetoes (Review Focus 2); pipeline applies event veto; event added after signal shows in Signal-page events list without changing status (Review Focus 1); export lists events; EventsCard add/delete calls API.
**Commit:** `feat: catalyst calendar with vetoes`.

### Task 4: Market levels + last-session VWAP
**Files:** `providers/enrich.py`, `export.py`, `api.py`; tests `test_enrich.py` (fixture `yahoo_5m.json`), `test_export.py`.
**Interfaces:** `market_levels(store, signal_date) -> dict[str, dict]` (SPY, QQQ: close, sma50, sma200, pct vs each, pct from 52w high, as of signal date); `fetch_session(symbol, day: date) -> {"vwap","high","low","volume"}` from Yahoo `interval=5m range=60d` filtered to `day` (regular session); enrichment adds `market_levels`, `session`; export section `## Market levels & last session`.
**Tests:** levels from synthetic bars truncated at signal date; VWAP computed from fixture; day outside data → unavailable.
**Commit:** `feat: market levels and last-session VWAP in export`.

### Task 5: Optional pullback rules + comparison script
**Files:** `engine/setups/pullback.py`, `defaults.yaml`, `settings_schema.py`, `export.py` (setup rule text reflects active options), create `backend/scripts/compare_rules.py`; tests `tests/engine/setups/test_pullback.py`, `tests/test_compare_rules.py`, `tests/test_admin_api.py`.
**Interfaces:** pullback `_frame` adds checks `not_too_deep` (depth ≤ max_depth_pct and drop ≤ max_depth_atr × ATR, each only when > 0) and `above_sma20` (only when required); disabled options are omitted from `checks`. `compare_rules.run(store, market, variants: dict[str, dict]) -> list[dict]` (overrides per variant, aggregate via odds `_trades`); CLI prints a table; default variants: baseline, depth20, depth2.5atr, sma20, depth20+sma20.
**Tests:** a 33% pullback passes by default and fails with max_depth_pct 0.20; close below SMA20 fails only when required; defaults keep existing tests green; compare_rules returns one row per variant with n/win/expectancy; saving a pullback setting marks stats stale (Review Focus 5).
**Commit:** `feat: optional pullback filters and rule comparison`.

### Task 6: Run the comparison + docs + verification
Download history for a broader stock sample here (≈300 large/mid caps), run `compare_rules.py`, record results in `docs/research/2026-12-03-pullback-rules.md`; README updates; live export check; screenshots of Signal page (events, insiders); full suites; push. Defaults unchanged unless the user approves.
