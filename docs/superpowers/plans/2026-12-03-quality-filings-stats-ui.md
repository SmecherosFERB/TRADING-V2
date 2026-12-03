# Data Quality, SEC Filings, Honest Stats & Modern UI Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Validate price data, veto real share offerings from SEC filing lists, show performance / out-of-sample / calibration on Stats, and modernise the interface.

**Architecture:** New `app/quality.py` (pandera) called from the pipeline; new `providers/filings.py` feeding `build_context`; `odds.setup_stats` collects per-trade rows that a new pure `engine/validation.py` turns into out-of-sample and calibration records stored per market/setup; new Stats endpoints (quantstats for performance); frontend gets a small component system and responsive layouts.

**Tech Stack:** existing + `pandera`, `quantstats` (matplotlib Agg).

**Spec:** `docs/superpowers/specs/2026-12-03-data-quality-filings-stats-ui-design.md`

## Global Constraints
- No request may carry the user's identity; filings come from `api.nasdaq.com` only.
- Every new network fetch: 5 s timeout, `retries=0`, best-effort, injectable, offline in tests.
- Defaults: `quality.max_move` 0.6 (crypto 0.9), `quality.stale_days` 5, `quality.error_window` 300 bars, high/low tolerance 0.005; `news.filing_offering_days` 30, `news.filing_shelf_days` 90, `news.veto_enabled.filing` true; offering forms {424B4, 424B5}; shelf forms {S-3, S-3ASR, S-1, F-3, F-1, 424B3} (+ "/A"); 424B2 ignored; frequent filer = more than 3 forms starting "424B" in the last 90 days; `validation.recent_years` 3; performance needs ≥ 5 closed trades.
- "Taken" live signals = closed, not vetoed (same set as `/api/stats` headline).
- UI keeps every existing feature and route; colours keep their meaning.

## Review Focus
1. **Old history with a bad bar** (null/inconsistent bar years ago) → symbol still scanned; issue listed as a warning. → Task 1 test.
2. **Frequent filer (bank) with a 424B5 / many 424B3** → no veto, no shelf warning. → Task 2 test.
3. **Calibration look-ahead**: a prior trade whose exit is after the signal date must not feed that signal's prediction; too few prior trades → no prediction, excluded. → Task 3 test.
4. **Performance with < 5 closed trades or signals without stored sizing** → `enough: false`; missing sizing falls back to current risk, no crash. → Task 4 test.
5. **Phone width on Today** → signals shown as cards (no clipped columns); desktop keeps the table. → Task 7 test.

---

### Task 1: Data quality (pandera)
**Files:** create `backend/app/quality.py`; modify `backend/pyproject.toml` (add `pandera>=0.20`), `app/defaults.yaml` (`quality:` block + `crypto_overrides.quality.max_move: 0.9`), `app/settings_schema.py` (3 fields: max_move, stale_days, error_window), `app/db.py` (table + functions), `app/engine/pipeline.py`, `app/admin_api.py`; frontend `components/admin/DataQualityTab.tsx`, `pages/Admin.tsx`, `lib/api.ts`, `lib/types.ts`; tests `tests/test_quality.py`, `tests/engine/test_pipeline.py`, `tests/test_admin_api.py`, `frontend/src/components/admin/DataQualityTab.test.tsx`.

**Interfaces:**
- Produces: `check_bars(bars: pd.DataFrame, market: str, session: date) -> list[dict]` — each `{"check": str, "severity": "error"|"warning", "detail": str, "first_date": "YYYY-MM-DD"|None}`; checks `positive_prices`, `high_low_consistency`, `dates_unique_increasing`, `negative_volume`, `big_move`, `stale`. Runs on `clean(bars)`; error-class checks are `error` only inside the last `quality.error_window` bars, else `warning`.
- Produces: `db.save_data_issues(conn, run_id, market, rows: list[dict])` (rows add `symbol`), `db.latest_data_issues(conn, market) -> list[dict]` (latest run that has rows for the market); `GET /api/admin/data-quality?market=` → `{"run_id", "issues": [...]}`; run summary gains `data_errors`, `data_warnings`.
- Pipeline: after `_update_bars`, symbols with any `error` are removed from `bars` used by setups, `_refresh_setup_stats` and `_rs_percentiles`; benchmarks are never removed (issues logged as warning); tracker untouched.

- [ ] **Step 1: failing tests** — `test_quality.py`: `test_clean_bars_have_no_issues` (make_bars 300 → `[]`); `test_recent_inconsistent_bar_is_error` (bar −5 with high < 0.99×close → one `error` `high_low_consistency`); `test_tiny_adjustment_rounding_tolerated` (high = close × 0.999 → `[]`); `test_old_bad_bar_is_only_warning` (bad bar at index 10 of 600 → severity `warning`) (Review Focus 1); `test_big_move_and_stale_warnings` (+80% day → `big_move` warning for stocks, none for crypto at +80%; last bar 10 trading days before session → `stale`). Pipeline: `test_symbol_with_data_error_is_skipped` (fetch returns AAA with a recent zero close → no AAA signal, summary `data_errors == 1`, issue stored), `test_benchmark_error_does_not_skip_regime` (SPY bad bar → regime still saved). Admin: `test_data_quality_endpoint`. Frontend: tab lists symbol/check/severity and shows "No data problems" when empty.
- [ ] **Step 2:** run → FAIL (module/functions missing).
- [ ] **Step 3:** implement (pandera `DataFrameSchema` with `lazy=True`, failure cases mapped to the check names; big_move/stale computed in plain pandas).
- [ ] **Step 4:** `cd backend && uv run pytest -q && uv run ruff check app scripts tests && cd ../frontend && npm test && npm run build` → all pass.
- [ ] **Step 5:** commit `feat: data-quality checks on price bars`.

### Task 2: SEC filings via Nasdaq + insider open-market flag
**Files:** create `backend/app/providers/filings.py`; modify `app/engine/context.py`, `app/engine/pipeline.py` (`Context.fetch_filings: Callable | None = None`, breaker), `app/engine/insights.py` (shelf warning), `app/providers/enrich.py` (`open_market`), `app/export.py`, `app/defaults.yaml`, `app/settings_schema.py`, `app/scheduler.py` or wherever the live `Context` is built (pass `fetch_filings`); frontend `components/NewsCard.tsx`, `components/InsidersCard.tsx`, `lib/types.ts`; tests `tests/providers/test_filings.py` (fixture `nasdaq_filings.json` recorded from ABSI), `tests/engine/test_context.py`, `tests/engine/test_pipeline.py`, `tests/engine/test_insights.py`, `tests/providers/test_enrich.py`, `tests/test_export.py`, `NewsCard.test.tsx`, `InsidersCard.test.tsx`.

**Interfaces:**
- Produces: `fetch_filings(symbol: str) -> list[{"form": str, "filed": "YYYY-MM-DD", "period": str|None}]` (form upper-cased, whitespace collapsed; newest first).
- Produces: `classify_filings(filings, signal_date: date) -> dict` in `engine/context.py`: `{"offering": dict|None, "offering_info": list, "shelf": list, "frequent": bool, "recent": list}` per Global Constraints (window = signal_date − days … signal_date + 1).
- `build_context(..., filings: list[dict] | None = None)` — `filings is None` means unavailable (keyword dilution veto as today, `"filings"` added to `unavailable` only when a fetcher was configured — pipeline passes the flag via `unavailable`); when a list: filing veto `f"Filing: {form} (share offering) filed {Mon D}"` if `veto_enabled.filing`, keyword dilution veto skipped; `context["filings"] = recent` (≤ 10, last 90 days), `context["shelf"] = shelf`.
- `insights()` adds warning code `shelf_registration` from `signal["context"]["shelf"]`.
- Insider trades gain `open_market: bool` (`type` in {"Buy", "Sell"}).

- [ ] **Step 1: failing tests** — provider: parse fixture (ABSI has `S-3ASR` 2026-11-12, `424B5` 2026-06-24); shape change raises. Context: `test_424b5_within_30_days_vetoes` (424B5 filed 10 days before → veto text "Filing: 424B5 (share offering) filed …"); `test_424b2_ignored`; `test_frequent_filer_no_veto_no_shelf` (5×424B3 + 424B5 in 90 days → no veto, shelf empty) (Review Focus 2); `test_shelf_only_warns` (S-3ASR 20 days before → no veto, `context["shelf"]` has it); `test_filings_loaded_skip_keyword_dilution` (dilution headline + empty filings list → no veto); `test_filings_unavailable_keep_keyword_veto` (filings None → keyword veto still applies); `test_filing_after_next_day_ignored`. Pipeline: `test_filings_breaker` (3 failures → no more calls), `test_filing_veto_applied`. Insights: shelf warning text contains "can sell new shares". Enrich: `open_market` true for "Buy", false for "Disposition (Non Open Market)". Export: filings listed in News & sentiment. Frontend: NewsCard shows "SEC filings" with form + date; InsidersCard greys non-open-market rows with label "not an open-market trade".
- [ ] **Step 2:** run → FAIL.
- [ ] **Step 3:** implement.
- [ ] **Step 4:** full suites (command as Task 1) → pass; live check `fetch_filings("ABSI")` and `("JPM")` → ABSI vetoable 424B5 history, JPM frequent.
- [ ] **Step 5:** commit `feat: SEC filings veto and shelf warnings (Nasdaq, no identity)`.

### Task 3: Per-trade rows, out-of-sample and calibration records
**Files:** modify `backend/app/engine/odds.py` (`_trades` rows add `"exit_date"`; `setup_stats(..., collect: list | None = None)` appends `{"symbol", "signal_date", "exit_date", "r", "bucket"}`), create `backend/app/engine/validation.py`, modify `app/db.py` (table `validation(market, setup, json, updated_at, PRIMARY KEY(market, setup))`, `save_validation`, `get_validation(conn, market) -> dict[setup, dict]`), `app/engine/pipeline.py` (`_refresh_setup_stats` builds and saves validation), `app/defaults.yaml` + schema (`validation.recent_years: 3`); tests `tests/engine/test_validation.py`, `tests/engine/test_odds.py`, `tests/engine/test_pipeline.py`.

**Interfaces:**
- Produces: `predict_walk_forward(rows: list[dict]) -> list[float | None]` (same order as rows); `periods(rows, today: date, recent_years: int) -> {"older": agg, "recent": agg, "cutoff": "YYYY-MM-DD"}`; `calibration(pairs: list[tuple[float, bool]]) -> list[{"bucket": "<30"|"30–40"|"40–50"|"50–60"|"60–70"|"≥70", "n", "predicted", "actual", "ci": [lo, hi]}]`; `build_validation(rows, today, recent_years) -> {"periods": ..., "calibration": ..., "n_trades": int}`. `agg = {"n", "win_rate", "win_ci", "expectancy", "expectancy_ci"}` (reuse `insights.wilson`, `insights.expectancy_ci`).
- Walk-forward rule (spec C3): for trade t, symbol prior = same-symbol trades with `exit_date < t.signal_date` and `signal_date >= t.signal_date − odds.max_years`; ≥ `odds.min_cases` → their win rate. Else universe prior in `t.bucket` (if bucket known) with `exit_date < t.signal_date`; ≥ `odds.min_setup_cases` → win rate; else all-states prior ≥ min → win rate; else `None`. Implement with rows sorted by `exit_date` and prefix win counts + `bisect` per (symbol), (bucket), (all) — O(n log n).

- [ ] **Step 1: failing tests** — `test_rows_have_exit_dates` (setup_stats with collect fills rows, `exit_date >= signal_date`); `test_no_lookahead` (symbol with 10 wins exiting after t's signal date and 0 before → prediction for t is not from the symbol) (Review Focus 3); `test_symbol_prior_used_when_enough` (12 prior exits, 9 wins → 0.75); `test_falls_back_to_bucket_then_all_then_none`; `test_calibration_buckets_and_ci` (pairs → bucket counts, ci within [0,1]); `test_periods_split_at_cutoff`; pipeline `test_validation_saved_on_stats_refresh`.
- [ ] **Step 2:** run → FAIL.
- [ ] **Step 3:** implement.
- [ ] **Step 4:** full backend suite + ruff → pass.
- [ ] **Step 5:** commit `feat: out-of-sample periods and walk-forward calibration records`.

### Task 4: Performance metrics (quantstats)
**Files:** modify `backend/pyproject.toml` (`quantstats>=0.0.64`), create `backend/app/performance.py`, modify `app/api.py`; frontend `components/PerformanceCard.tsx`, `pages/Stats.tsx`, `lib/api.ts`, `lib/types.ts`; tests `tests/test_performance.py`, `tests/test_api.py`, `PerformanceCard.test.tsx`.

**Interfaces:**
- Produces: `daily_returns(rows: list[dict], fallback_risk_pct: float) -> pd.Series` (index = exit dates, value = Σ r × effective_risk_pct/100; effective risk from `row["sizing"]["effective_risk_pct"]`, else fallback); `performance(rows, fallback_risk_pct) -> dict` → `{"enough": bool, "n": int, "total_return", "max_drawdown", "sharpe", "sortino", "profit_factor", "win_streak", "loss_streak", "best_r", "worst_r", "monthly": [{"month": "YYYY-MM", "ret"}]}` (quantstats.stats functions; `enough` false below 5 trades, other fields omitted).
- `GET /api/stats/performance?market=&setup=` (rows = closed, not vetoed; need `sizing` per row — extend `db.closed_outcomes` select if missing); `GET /api/stats/report.html` → `text/html` attachment `trading-v2-report.html` (quantstats `reports.html`, no benchmark, `matplotlib.use("Agg")`), 404 with "Not enough closed signals" below 5.

- [ ] **Step 1: failing tests** — `test_daily_returns_use_stored_risk_and_fallback` (row with sizing 0.5 and r 2 → 0.01; row without sizing, fallback 1 → r × 0.01) (Review Focus 4); `test_performance_not_enough_below_5`; `test_performance_metrics` (6 trades → max_drawdown ≤ 0, profit_factor > 0, monthly non-empty); API `test_performance_endpoint`, `test_report_html_download` (≥ 5 closed → 200 text/html; else 404). Frontend: card shows metrics, the "assumes every signal taken at its stored risk" note, a "Download full report" link, and "Needs at least 5 closed signals (now N)" when not enough.
- [ ] **Step 2:** run → FAIL.
- [ ] **Step 3:** implement.
- [ ] **Step 4:** full suites → pass.
- [ ] **Step 5:** commit `feat: performance metrics and quantstats report`.

### Task 5: Validation API + Stats UI (out-of-sample, calibration)
**Files:** modify `backend/app/api.py`; frontend create `components/OutOfSampleCard.tsx`, `components/CalibrationCard.tsx`; modify `pages/Stats.tsx`, `lib/api.ts`, `lib/types.ts`; tests `tests/test_api.py`, `OutOfSampleCard.test.tsx`, `CalibrationCard.test.tsx`.

**Interfaces:**
- Consumes: `db.get_validation`, `validation.periods/calibration` (Task 3), `scoring.pick_odds`.
- `GET /api/stats/validation?market=stocks|crypto` → `{"setups": {setup: {"periods": {...}, "live": agg, "calibration": [...]}}, "live_calibration": [...], "updated_at"}`; live = closed, not vetoed signals of that market (per setup for `live`); live predicted = `pick_odds(odds_symbol, odds_setup).win_rate` from stored odds (skip when None); `{"setups": {}}` when nothing stored.
- Calibration chart: Recharts `ComposedChart`/`ScatterChart` — x predicted %, y actual %, diagonal reference line 0–100, error bars from `ci`, dot size by n; table under it with a verdict per bucket: `|actual − predicted| < 5 pts` → "about right", else "overestimates by N points" / "underestimates by N points".

- [ ] **Step 1: failing tests** — API: stored validation + 2 closed live signals → `live.n == 2`, `live_calibration` bucket from pick_odds; empty DB → `{"setups": {}}`. Frontend: OutOfSampleCard renders three columns "Older years", "Last 3 years", "Live tracked" with n and ranges plus the in-sample explanation; CalibrationCard renders the verdict "overestimates by 18 points" for predicted 0.78 / actual 0.60, and the empty message "computed at the next universe-stats refresh".
- [ ] **Step 2:** run → FAIL.
- [ ] **Step 3:** implement.
- [ ] **Step 4:** full suites → pass.
- [ ] **Step 5:** commit `feat: out-of-sample and calibration on Stats`.

### Task 6: Component system, Run control, navigation
**Files:** modify `frontend/src/components/ui/index.tsx`, `components/RunButton.tsx`, `components/AppShell.tsx`, and every file with a raw `<button>` (`admin/LogsTab.tsx`, `admin/SettingsTab.tsx`, `OddsCard.tsx`, `EventsCard.tsx`, `RegimeCard.tsx`, `pages/Today.tsx`), `index.css` (focus ring, card gradient tokens); tests `components/ui/ui.test.tsx`, `AppShell.test.tsx`.

**Interfaces:**
- Produces: `Button({variant?: 'primary'|'secondary'|'ghost'|'danger', size?: 'sm'|'md', ...})` (sm 32 px, md 36 px, `min-h-10 sm:min-h-0` on phones, `focus-visible:ring-2 ring-emerald-400/60`); `IconButton({label: string, icon, variant?, size?})` (aria-label + title = label); `ToggleChip({pressed, onClick, dot?: 'green'|'amber'|'red', count?: number, children})` (`aria-pressed`). Existing `variant="ghost"` callers keep working.
- Run control: `secondary` Button "Run" + menu; while running a pill `Running stocks…`/`Running crypto…` with spinner; phones show icon + "Run".
- Nav: icons `LayoutDashboard` (Today), `BarChart3` (Stats), `SlidersHorizontal` (Settings), `ShieldCheck` (Admin); desktop top nav with icon + label; phones: `fixed bottom-0` tab bar (`sm:hidden`, safe-area padding) and the top nav hidden; main content gets bottom padding on phones.

- [ ] **Step 1: failing tests** — ui: ToggleChip has `aria-pressed="true"` when pressed and shows count; IconButton has accessible name and title; Button sizes apply classes. AppShell: renders a bottom nav (`aria-label="Primary mobile"`) with 4 links; Run control shows "Running stocks…" when runs report stocks running.
- [ ] **Step 2:** run → FAIL.
- [ ] **Step 3:** implement; replace all raw `<button>`s (`grep -rn "<button" src | grep -v test` lists only `components/ui`).
- [ ] **Step 4:** `npm test && npm run build` → pass.
- [ ] **Step 5:** commit `feat(ui): button system, run control, icon navigation`.

### Task 7: Today cards & filters, regime card, Signal page, polish
**Files:** modify `frontend/src/pages/Today.tsx`, `components/SignalsTable.tsx` (add `SignalCards` list for phones), `components/RegimeCard.tsx`, `pages/SignalDetail.tsx`, `components/PriceChart.tsx`, `components/ui/index.tsx` (Card style), `index.css`; tests `pages/Today.test.tsx`, `RegimeCard.test.tsx`.

**Interfaces:**
- Today: one filter row — market `Segmented` + status `ToggleChip`s with dots (confirmed green, watch amber, no buy red) and counts from the loaded signals; table wrapped `hidden sm:block`, cards list `sm:hidden` (`aria-label="Signals list"`), each card a link to the signal with symbol, status badge, score, setup, entry/stop, history %, expectancy.
- RegimeCard: whole header is a button toggling details with visible "Details"/"Hide" text.
- SignalDetail: header actions grouped right; Download .md uses `secondary` style. PriceChart marker: `position: 'belowBar'`, `shape: 'arrowUp'`, text removed (tooltip-free arrow) so it never covers price-line labels.
- Polish: Card `rounded-2xl`, `bg-gradient-to-b from-zinc-900/80 to-zinc-900/40 ring-1 ring-white/5`; secondary text `text-zinc-400`; primary Button `shadow-[0_0_0_1px_rgba(16,185,129,.3),0_4px_14px_-4px_rgba(16,185,129,.5)]`.

- [ ] **Step 1: failing tests** — Today: renders both the table and the `Signals list` cards, status chips show counts and filter (Review Focus 5); RegimeCard: clicking the header shows component details and text "Hide".
- [ ] **Step 2:** run → FAIL.
- [ ] **Step 3:** implement.
- [ ] **Step 4:** `npm test && npm run build` → pass; screenshots desktop 1440 and iPhone 13 of Today, Signal, Stats, Admin checked by eye (no clipped columns, no overlapping chart labels).
- [ ] **Step 5:** commit `feat(ui): phone cards, unified filters, regime card, chart marker, polish`.

### Task 8: Docs, live verification, push
README: data-quality tab, SEC filings veto (no identity), Stats sections, interface; live checks (filings ABSI/JPM, a run with data checks, Stats page with the research cache's validation if available); full suites; screenshots sent to the user; push.
