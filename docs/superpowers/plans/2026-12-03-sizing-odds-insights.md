# Sizing, Universe Odds, Insights & Export Enrichment Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Fix plan sizing and empty universe odds, surface uncertainty and structure risks, and enrich the export with company/sector context.

**Architecture:** Signals gain a stored `sizing` record; the API derives a live re-sized plan. Universe stats fall back to the all-states bucket and survive runs without a benchmark. A pure `insights` module computes intervals and warnings for the API and export. A best-effort `enrich` provider adds company/sector data at export time.

**Tech Stack:** existing.

**Spec:** `docs/superpowers/specs/2026-12-03-sizing-odds-insights-design.md`

## Global Constraints
- Stored plans are never rewritten; current-settings sizing is derived on read.
- Defaults: `plan.reduced_risk_mult: 0.5` (applies when regime entries ∈ {reduced, no}); `plan.wide_stop_pct: 10`; MC mismatch threshold 0.25; big move = |ret| ≥ max(0.05, 2.5 × median |ret| of last 60 bars).
- Signal-date data only for anything about the setup (sector ETF stats, 52-week high, big moves); export-time snapshots are labelled "as of export time".
- Every network call in the export is best-effort and injectable; tests stay offline.

## Review Focus
1. **Signals stored before this change** (no `sizing`) → API/export still render; "sized on signal date" shows "unknown", current-settings sizing still computed. → Task 1 test.
2. **Settings capital tiny / stop distance 0** → qty 0, no division error. → Task 1 test.
3. **Universe bucket empty but "all" has cases** → fallback used and labelled; both empty → "no cases". → Task 2 test.
4. **Win rate 0% or 100% with tiny n** → Wilson interval still within [0,1]. → Task 3 test.
5. **Export when TradingView/Nasdaq/ETF fetch all fail** → section says unavailable, download succeeds. → Task 4 test.

---

### Task 1: Sizing record, reduced-regime risk, current-settings plan
**Files:** `backend/app/engine/plan.py`, `backend/app/models.py`, `backend/app/db.py`, `backend/app/engine/pipeline.py`, `backend/app/api.py`, `backend/app/settings_schema.py`, `backend/app/defaults.yaml`, `backend/app/export.py`, `frontend/src/lib/types.ts`, `frontend/src/components/SignalCards.tsx`; tests `backend/tests/engine/test_plan.py`, `backend/tests/test_db.py`, `backend/tests/test_api.py`, `backend/tests/test_export.py`, `frontend/src/components/PlanCard.test.tsx`.
**Interfaces:**
- `effective_risk_pct(risk_pct: float, entries: str) -> float` (× `plan.reduced_risk_mult` when entries ∈ {reduced, no}).
- `build_plan(c, regime, capital, risk_pct) -> tuple[TradePlan, dict]` — second item `sizing = {capital, risk_pct, effective_risk_pct, exposure_ceiling, entries}`.
- `Signal.sizing: dict | None = None`; DB column `sizing_json` (migration); `get_signal` returns `sizing`.
- `resize(signal: dict, settings: dict) -> dict` in plan.py → `{qty, risk_amount, position_value, effective_risk_pct}` using stored `exposure_ceiling`/`entries` (defaults 100/"yes" when sizing missing).
- `GET /api/signals/{id}` adds `plan_now`.
- Export plan section: "Sized on the signal date with capital X, risk Y% (effective Z% — regime: reduced)" or "unknown (signal predates sizing records)"; then "With your current settings (capital A, risk B%): N units, risk R, value V".
- PlanCard: when `plan_now.qty != qty`, a line "With your current settings: N (risk R)".
- Tests: `test_reduced_regime_halves_risk` (capital 10000, 1%, entries reduced → risk 50); `test_build_plan_returns_sizing`; `test_resize_uses_current_settings` (signal sized 10000/1% → settings 1000/2% → qty 4 for entry 28, stop 23.87); `test_resize_tiny_capital_and_zero_risk` (Review Focus 2); `test_sizing_migration_and_missing_sizing` (Review Focus 1); API `test_signal_detail_has_plan_now`; export `test_export_shows_both_sizings`; frontend PlanCard shows current-settings line.
- Commit `fix: store sizing inputs, reduced-regime risk, current-settings plan`.

### Task 2: Universe odds robustness + System counts
**Files:** `backend/app/models.py` (`OddsResult.bucket: str | None = None`), `backend/app/engine/odds.py`, `backend/app/engine/pipeline.py`, `backend/app/admin_api.py`, `backend/app/db.py`, `backend/app/export.py`, `frontend/src/components/OddsCard.tsx`, `frontend/src/components/admin/SystemTab.tsx`, `frontend/src/lib/types.ts`; tests `test_odds.py`, `test_pipeline.py`, `test_admin_api.py`.
**Interfaces:**
- `setup_stats(...)` returns only `{"all": ...}` when `benchmark is None` (each result's `bucket` set: "all"/"bull"/"bear").
- `pick_setup_odds(conn, market, setup, bucket) -> OddsResult | None` in pipeline: bucket result if `n >= odds.min_setup_cases`, else "all" if that has ≥ min, else the larger of the two (may be None).
- `db.setup_stats_counts(conn) -> dict[market][setup][bucket] = n`; `/api/admin/system` adds `setup_stats_counts`.
- Export/OddsCard name the bucket: "same market state (benchmark above its 200-day average)" / "below" / "all market states".
- Tests: `test_setup_stats_without_benchmark_only_all`; `test_pipeline_falls_back_to_all_bucket` (Review Focus 3: save bull n=0, all n=40 → stored `odds_setup.bucket == "all"`); `test_system_reports_counts`.
- Commit `fix: universe odds fall back to all states; counts in System`.

### Task 3: Insights (intervals + warnings)
**Files:** create `backend/app/engine/insights.py`; modify `api.py`, `export.py`, `defaults.yaml`, `settings_schema.py`, `frontend/src/components/{OddsCard,SignalCards}.tsx`, `frontend/src/lib/types.ts`; tests `backend/tests/engine/test_insights.py`, `test_api.py`, `test_export.py`, `frontend/src/components/OddsCard.test.tsx`.
**Interfaces:**
- `wilson(wins: int, n: int, z: float = 1.96) -> tuple[float, float] | None`.
- `expectancy_ci(rs: list[float]) -> tuple[float, float] | None` (n ≥ 5; mean ± 1.96·sd/√n).
- `insights(signal: dict, bars: pd.DataFrame | None) -> dict` → `{winrate_ci_symbol, winrate_ci_setup, expectancy_ci_symbol, warnings: list[{code, text}]}`; codes `mc_mismatch`, `target_above_52w_high`, `wide_stop`.
- `GET /api/signals/{id}` adds `insights`; export adds an "**Uncertainty & warnings**" block at the end of Historical odds; OddsCard shows "95% range a–b%"; a "Warnings" list (amber) on the Signal page.
- Tests: `test_wilson_bounds` (Review Focus 4: (0,3), (3,3), (7,9) → within [0,1], (7,9) ≈ (0.45, 0.94)); `test_expectancy_ci`; `test_mc_mismatch_warning` (history 0.78 vs MC 0.37 → warning); `test_target_above_52w_high_warning`; `test_wide_stop_warning` (14.2% > 10%); API and export include them; frontend renders the range and a warning.
- Commit `feat: uncertainty intervals and structure warnings`.

### Task 4: Export enrichment
**Files:** create `backend/app/providers/enrich.py`; modify `export.py`, `api.py`; tests `backend/tests/providers/test_enrich.py` (fixtures recorded: `tv_profile.json`, `nasdaq_short_interest.json`), `backend/tests/test_export.py`.
**Interfaces:**
- `fetch_profile(symbol) -> dict` (TradingView: sector, industry, float_shares, premarket_close, premarket_change; tickers on NASDAQ/NYSE/AMEX).
- `fetch_short_interest(symbol) -> dict` (Nasdaq latest row: settlement_date, shares, days_to_cover).
- `sector_etf(sector: str, industry: str) -> str` (map in enrich.py; default "SPY").
- `build_enrichment(signal: dict, bars, store, fetch_profile=..., fetch_short=..., fetch_bars=...) -> dict` → `{profile, short, etf: {symbol, ret_1m, ret_3m, above_sma50, above_sma200, rs_3m}, big_moves: [...], unavailable: [...]}`; ETF stats and big moves as of the signal date.
- Export: "## Company & sector context" (stocks; crypto: "Not applicable for crypto"), inserted before "## Price data"; big moves list inside Price data. Endpoint passes injectable enrichment (Context-like defaults).
- Tests: `test_profile_and_short_parse`; `test_sector_etf_map` (Biotechnology→XBI, Semiconductors→SMH, Finance→XLF, unknown→SPY); `test_big_moves_from_bars`; `test_export_enrichment_section`; `test_export_enrichment_all_sources_down` (Review Focus 5).
- Commit `feat: company & sector context in export`.

### Task 5: Docs + verification
README updates; live export check against real sources (`curl` the export, read it fully); screenshots of the Signal page (plan line, ranges, warnings); full suites; push.
