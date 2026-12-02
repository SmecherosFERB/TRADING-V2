# Admin Page + English UI Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add an Admin page (in-app logs, detailed runs, sources, advanced settings, system info) and translate the whole app to English.

**Architecture:** A `logging.Handler` persists log records to a new SQLite `logs` table, tagged with the current run via a context variable. Advanced settings are validated against a backend schema and stored as flat dotted-key overrides in the `settings` table; `get_param` merges them over `defaults.yaml`. New `/api/admin/*` endpoints feed a tabbed React page. All user-facing text (frontend and backend-generated) becomes English with `en-US` formatting.

**Tech Stack:** existing — Python 3.12, FastAPI, sqlite3, APScheduler; React 19, TypeScript, Tailwind v4, TanStack Query, Vitest.

**Spec:** `docs/superpowers/specs/2026-12-02-admin-and-english-design.md` (base spec: `docs/superpowers/specs/2026-12-02-trading-signals-app-design.md`)

## Global Constraints

- No authentication; never mount or call the Docker socket.
- Logs retained 30 days; log list page size default 200, newest first.
- Overrides survive image rebuilds (stored in the DB in the data volume).
- `TV2_UNIVERSE_LIMIT` env wins over the `universe.symbol_limit` setting.
- English everywhere a user can read it; `Intl` locale `en-US`. Zones: `Risk-on`, `Neutral`, `Cautious`, `Risk-off`.
- Existing trading behaviour is unchanged while no override is set (all current tests keep passing, with copy updated).
- Tests never touch the network.

## Review Focus

1. **Thousands of log lines during a first run from 8 worker threads** — logging must not crash or deadlock the run, and a DB write failure inside the handler must be swallowed. → tests in Task 1.
2. **Contradictory settings** (watch threshold ≥ confirm threshold, min ATR multiple ≥ max) → 422 with a per-field message, nothing saved. → test in Task 2.
3. **A stored override whose key no longer exists in the schema/defaults** (after an upgrade) → ignored, app starts. → test in Task 2.
4. **Regime rows saved before the translation** (Romanian zone names) → shown in English in stats. → test in Task 4.
5. **A schedule time changed while the app runs** → jobs fire at the new time without restart. → test in Task 3.

---

## File Structure

```
backend/app/logs.py              DbLogHandler, run_context, install_logging, prune
backend/app/settings_schema.py   Field schema, read/validate helpers
backend/app/config.py            + overrides merge (set_overrides, effective_defaults)
backend/app/db.py                + logs table/queries, overrides storage, mark_setup_stats_stale
backend/app/defaults.yaml        + setups.enabled, universe.symbol_limit
backend/app/engine/pipeline.py   + run_context, logging, enabled setups, symbol limit
backend/app/scheduler.py         + reschedule()
backend/app/admin_api.py         APIRouter for /api/admin/*
backend/app/api.py               + install logging, load overrides, include router, English copy
frontend/src/pages/Admin.tsx + components/admin/{LogsTab,RunsTab,SettingsTab,SystemTab}.tsx
```

---

### Task 1: Log capture

**Files:**
- Create: `backend/app/logs.py`
- Modify: `backend/app/db.py` (schema + `insert_log`, `query_logs`, `prune_logs`), `backend/app/engine/pipeline.py` (run context + log calls)
- Test: `backend/tests/test_logs.py`

**Interfaces:**
- Produces:
  - table `logs(id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT, level TEXT, logger TEXT, message TEXT, market TEXT, run_id INTEGER, traceback TEXT)` + indexes on `ts` and `run_id`.
  - `db.query_logs(conn, level: str | None = None, market: str | None = None, run_id: int | None = None, q: str | None = None, before_id: int | None = None, limit: int = 200) -> list[dict]` — `level` is a minimum (`WARNING` returns WARNING + ERROR + CRITICAL); `q` is case-insensitive substring on message/logger; newest first by id.
  - `db.prune_logs(conn, days: int = 30) -> int`.
  - `logs.run_context(market: str, run_id: int)` — context manager setting a `ContextVar` read by the handler (propagated to worker threads by passing `contextvars.copy_context()` into the executor submits in `_update_bars`).
  - `logs.DbLogHandler(db_path: Path)` — `emit` inserts one row using a per-handler lock and its own connection; any exception goes to `self.handleError` (never raises).
  - `logs.install_logging(db_path: Path, level: int = logging.INFO) -> DbLogHandler` — idempotent (replaces a previous `DbLogHandler` on the root logger); also sets `uvicorn.error` and `apscheduler` to propagate WARNING+.
- Pipeline log lines (logger `app.pipeline`): `run started` / `run finished` (info, summary in message), `universe: N symbols from <source>`, `bars failed for SYM: <error>` (warning), `input unavailable: <name>: <error>` (warning), `signal SYM setup status score` (info), unhandled exception (`log.exception`, error with traceback). `run_market` wraps its body in `run_context(market, run_id)` and calls `prune_logs` at the end.

- [ ] **Step 1: Write failing tests** — `test_handler_writes_rows_with_run_context` (inside `run_context("stocks", 7)`, `logging.getLogger("t").warning("boom")` → `query_logs(conn, run_id=7)[0]` has level WARNING, market "stocks"); `test_level_is_minimum_and_search` (info+warning+error rows; `level="WARNING"` → 2 rows; `q="BOO"` matches "boom"); `test_traceback_stored_for_exceptions` (`log.exception` inside except → `traceback` contains "ZeroDivisionError"); `test_concurrent_threads` (8 threads × 50 records → 400 rows); `test_handler_never_raises_on_db_error` (handler pointed at a path inside a file, emitting does not raise); `test_prune_removes_old_rows`; `test_pipeline_run_logs_are_tagged` (reuse `tests/engine/test_pipeline.py` `ctx` helper + `install_logging(tmp/"t.db")`; after `run_market`, `query_logs(conn, run_id=<run id>)` contains "run finished").
- [ ] **Step 2:** `uv run pytest -q tests/test_logs.py` → FAIL.
- [ ] **Step 3:** Implement.
- [ ] **Step 4:** Full backend suite → PASS.
- [ ] **Step 5:** Commit `feat(logs): persist application logs with run context`.

---

### Task 2: Settings schema + overrides

**Files:**
- Create: `backend/app/settings_schema.py`
- Modify: `backend/app/config.py`, `backend/app/db.py`, `backend/app/defaults.yaml`, `backend/app/engine/pipeline.py`
- Test: `backend/tests/test_settings_schema.py`, additions to `backend/tests/test_config.py`, `backend/tests/engine/test_pipeline.py`

**Interfaces:**
- Produces:
  - `defaults.yaml`: `setups.enabled: {vcp: true, momentum_burst: true, pullback: true, high52: true}`, `universe.symbol_limit: 0`.
  - `config.set_overrides(flat: dict[str, Any]) -> None` (dotted keys; keys whose parent path does not exist in defaults are ignored), `config.effective_defaults() -> dict` (defaults with overrides deep-set; cached until next `set_overrides`). `get_param` reads `effective_defaults()`.
  - `settings_schema.Field(key: str, group: str, label: str, help: str, type: Literal["int","float","bool","time"], min: float | None = None, max: float | None = None, unit: str = "")`; `SCHEMA: list[Field]` — groups and keys:
    - Schedule: `schedule.stocks` (time, New York), `schedule.crypto` (time, UTC)
    - Universe: `universe.min_price` (float 1–1000 $), `universe.min_dollar_volume` (float 1e6–1e9 $), `universe.crypto_top_n` (int 10–250), `universe.symbol_limit` (int 0–5000, 0 = no limit)
    - Setups: `setups.enabled.vcp|momentum_burst|pullback|high52` (bool), `setups.high52.volume_mult` (1–5), `setups.momentum_burst.min_return` (0.01–0.2), `crypto_overrides.setups.momentum_burst.min_return` (0.01–0.3), `setups.vcp.max_last_contraction` (0.02–0.3), `crypto_overrides.setups.vcp.max_last_contraction` (0.02–0.4), `setups.pullback.min_pullback` (0.01–0.3)
    - Plan: `plan.min_atr_mult` (0.5–5), `plan.max_atr_mult` (1–10), `plan.max_position_pct` (1–100 %)
    - Tracking: `odds.max_bars` (int 3–120 bars), `odds.target_r` (1–10 R), `odds.min_cases` (int 3–100), `odds.min_setup_cases` (int 10–500)
    - Scoring: `scoring.confirm_min_score` (int 0–100), `scoring.watch_min_score` (int 0–100)
    - Costs: `costs.stocks` (0–0.02), `costs.crypto` (0–0.03)
  - `settings_schema.current(overrides: dict) -> list[dict]` → per field `{key, group, label, help, type, min, max, unit, value, default, overridden}` (time values as `"HH:MM"`).
  - `settings_schema.validate(patch: dict[str, Any], overrides: dict) -> tuple[dict[str, Any], dict[str, str]]` → (flat overrides to store, errors by key). Time `"HH:MM"` expands to `<key>.hour` / `<key>.minute`. Cross-field rules evaluated on the merged result: `scoring.watch_min_score < scoring.confirm_min_score`, `plan.min_atr_mult < plan.max_atr_mult`. Unknown key → error "Unknown setting".
  - `db.get_overrides(conn) -> dict`, `db.put_overrides(conn, flat: dict) -> dict` (merge), `db.delete_overrides(conn, keys: list[str] | None) -> dict` (None = all; a time key deletes `.hour`/`.minute`), `db.mark_setup_stats_stale(conn) -> None` (deletes setup_stats rows). `get_settings` no longer returns the `overrides` key.
  - `settings_schema.STATS_PREFIXES = ("setups.", "crypto_overrides.setups.", "plan.", "odds.", "costs.")`.
  - Pipeline: setups with `setups.enabled.<name>` false are skipped (signals and setup stats); symbol limit = env `TV2_UNIVERSE_LIMIT` else `universe.symbol_limit` if > 0.

- [ ] **Step 1: Write failing tests** — `test_override_changes_get_param` (`set_overrides({"odds.max_bars": 30})` → `get_param("odds.max_bars") == 30`; `set_overrides({})` restores 20); `test_unknown_override_key_ignored` (Review Focus 3: `set_overrides({"nope.x": 1, "odds.gone.y": 2})` does not raise and `get_param("odds.max_bars") == 20`); `test_crypto_override_key`; `test_validate_ranges_and_types` (`odds.max_bars: 500` → error; `"abc"` for float → error; `setups.enabled.vcp: false` ok); `test_validate_cross_field` (Review Focus 2: `{"scoring.watch_min_score": 80}` with default confirm 70 → error on `scoring.watch_min_score`); `test_time_field_roundtrip` (`{"schedule.stocks": "17:05"}` → stored `schedule.stocks.hour == 17`, `.minute == 5`; `current()` shows `"17:05"`, `overridden` True); `test_overrides_storage_and_reset`; `test_disabled_setup_is_skipped` (pipeline test with `setups.enabled.high52` false → no high52 signal for BRK).
- [ ] **Step 2:** Run → FAIL. **Step 3:** Implement (tests call `set_overrides({})` in teardown via an autouse fixture in `tests/conftest.py`). **Step 4:** Full suite → PASS.
- [ ] **Step 5:** Commit `feat(settings): schema-validated overrides over defaults.yaml`.

---

### Task 3: Admin API + live rescheduling

**Files:**
- Create: `backend/app/admin_api.py`
- Modify: `backend/app/api.py` (install logging + load overrides at create_app, include router, keep scheduler on `app.state`), `backend/app/scheduler.py`
- Test: `backend/tests/test_admin_api.py`, addition to `backend/tests/test_scheduler.py`

**Interfaces:**
- Consumes: Tasks 1–2.
- Produces: `make_admin_router(db_path: Path, store: BarStore, runner: Runner, get_scheduler: Callable[[], BackgroundScheduler | None]) -> APIRouter` mounted at `/api/admin`:
  - `GET /logs?level&market&run_id&q&before_id&limit` → list (limit ≤ 1000)
  - `GET /logs/export?…` → `text/plain`, one line per record `ts LEVEL logger [market#run] message` + indented traceback, filename header `trading-v2-logs.txt`
  - `GET /settings` → `settings_schema.current(...)`
  - `PUT /settings` body `{key: value}` → 422 `{"detail": {"errors": {key: msg}}}` or 200 new `current(...)`; on success `set_overrides`, `reschedule` if a `schedule.` key changed, `mark_setup_stats_stale` if any key starts with `STATS_PREFIXES`
  - `DELETE /settings/{key}` and `DELETE /settings` → reset, same side effects
  - `GET /system` → `{version, data_dir_bytes, db_bytes, cached_symbols: {stocks, crypto}, setup_stats_updated: {stocks, crypto}, next_runs: {stocks, crypto, catch_up}}` (version from env `TV2_VERSION`, else "dev")
  - `POST /setup-stats/recompute?market=` → marks stale + `runner.start(market)`; 409 if running, 422 unknown market
- `scheduler.reschedule(sched: BackgroundScheduler) -> None` — reschedules jobs `stocks` and `crypto` with `CronTrigger`s from current `get_param("schedule.*")`.
- Dockerfile: `ARG TV2_VERSION=dev` + `ENV TV2_VERSION=$TV2_VERSION`.

- [ ] **Step 1: Write failing tests** — `test_logs_endpoint_filters_and_export`; `test_settings_get_put_reset` (PUT `{"odds.max_bars": 30}` → 200 and `get_param` 30; DELETE key → 20); `test_settings_put_422_has_field_errors`; `test_stats_keys_mark_setup_stats_stale` (seed setup_stats; PUT `costs.stocks` → `setup_stats_updated(conn,"stocks") is None`); `test_system_info`; `test_recompute_409_when_running`; `test_reschedule_moves_job_time` (Review Focus 5: real `setup_scheduler` not started; `set_overrides({"schedule.crypto.hour": 3})`; `reschedule(sched)` → job `crypto` trigger fields contain hour `3`).
- [ ] **Step 2:** Run → FAIL. **Step 3:** Implement. **Step 4:** Full suite → PASS.
- [ ] **Step 5:** Commit `feat(admin): admin API for logs, settings, system`.

---

### Task 4: Backend copy in English

**Files:**
- Modify: `backend/app/engine/regime_common.py` (zones), `regime_stocks.py`, `regime_crypto.py`, `scoring.py`, `api.py` (HTTP error messages, validator messages, `"necunoscut"` → `"unknown"`, legacy zone mapping), `settings_schema.py` labels/help already English
- Test: update `backend/tests/engine/test_regime_stocks.py`, `test_regime_crypto.py`, `test_scoring.py`, `test_api.py`

**Interfaces:**
- Produces: zones `"Risk-on" | "Neutral" | "Cautious" | "Risk-off"`; `api.LEGACY_ZONES = {"Neutru": "Neutral", "Prudent": "Cautious", "necunoscut": "unknown"}` applied in `/api/stats` `by_zone` and `/api/regime`. Example copy: `"Breadth 8MA 0.59, 200MA trend falling"`, `"Market regime does not allow new entries"`, `"Historical sample too small to confirm"`, `"Signal not found"`.

- [ ] **Step 1: Update tests to English expectations + add `test_legacy_romanian_zone_shown_in_english`** (Review Focus 4: regime saved with zone "Prudent" → stats `by_zone` key "Cautious").
- [ ] **Step 2:** Run → FAIL. **Step 3:** Translate. **Step 4:** `grep -rnP "[ăâîșț]" backend/app` → no output; full suite PASS.
- [ ] **Step 5:** Commit `feat: English backend copy`.

---

### Task 5: Frontend in English

**Files:**
- Modify: `frontend/src/lib/{format,labels}.ts` and their tests, all components/pages with Romanian copy, `frontend/index.html` (`lang="en"`), `frontend/src/pages/Settings.tsx` (keep only the account/watchlist form; runs and sources move to Admin in Task 6)
- Test: `format.test.ts`, `labels.test.ts`, `OddsCard.test.tsx`, `Settings.test.tsx` updated

**Interfaces:**
- Produces: `fmtR(0.9) === "+0.9R"`, `fmtR(-1.02) === "-1.0R"`, `fmtPrice(60430.41) === "60,430"`, `fmtPrice(351.194) === "351.19"`, `fmtPct(0.6123, 1) === "61.2%"`, `fmtMoney(10000) === "10,000"`; `STATUS_LABEL = {confirmed: "Confirmed", watch: "Watch", no_buy: "No buy"}`; `ENTRIES_LABEL = {yes: "Entries allowed", reduced: "Reduced entries", no: "No new entries"}`; `OUTCOME_LABEL = {pending: "Waiting for entry", open: "In progress", target: "Target hit", stop: "Stop hit", expired: "Expired", not_triggered: "Not triggered"}`; nav `Today | Stats | Settings | Admin`; routes renamed `/semnal/:id` → `/signal/:id`, `/statistici` → `/stats`, `/setari` → `/settings` (`App.tsx`, `SignalsTable`, `SignalDetail`, `AppShell`); Settings validation message `"Risk must be between 0 and 5%"`; survivorship note contains "survivors".

- [ ] **Step 1:** Update the four test files to the English values above.
- [ ] **Step 2:** `npm test` → FAIL. **Step 3:** Translate every string. **Step 4:** `grep -rnP "[ăâîșț]" frontend/src frontend/index.html` → no output; `npm test` and `npm run build` PASS.
- [ ] **Step 5:** Commit `feat(frontend): English UI`.

---

### Task 6: Admin page

**Files:**
- Create: `frontend/src/pages/Admin.tsx`, `frontend/src/components/admin/{LogsTab,RunsTab,SettingsTab,SystemTab}.tsx`
- Modify: `frontend/src/lib/{api,types}.ts`, `frontend/src/App.tsx` (lazy route `/admin`), `frontend/src/components/AppShell.tsx` (nav link)
- Test: `frontend/src/components/admin/SettingsTab.test.tsx`, `LogsTab.test.tsx`

**Interfaces:**
- Consumes: Task 3 endpoints.
- Produces: `api.ts` — `getLogs(p)`, `logsExportUrl(p): string`, `getAdminSettings()`, `putAdminSettings(patch)`, `resetAdminSetting(key)`, `resetAllAdminSettings()`, `getSystem()`, `recomputeSetupStats(market)`; types `LogRow`, `AdminField`, `SystemInfo`.
  - Tabs (segmented control, tab kept in URL `?tab=`): **Logs** (level select All/Info/Warnings/Errors, market select, run id from Runs tab link, search box with 300 ms debounce, "Load older" via `before_id`, auto-refresh 3 s while `runs.running` has a true value, rows colored by level, click to expand traceback, Export button = link to `logsExportUrl`), **Runs** (table of `getRuns()` with expandable full summary JSON pretty-printed, failed symbols list, "View logs" → Logs tab filtered by run id), **Sources** (existing `SourcesCard`), **Settings** (fields grouped by `group`, input per type: number with min/max/unit, toggle for bool, `type="time"` for time; "default: X" hint and a reset icon when overridden; Save sends only changed keys; field errors from 422 shown under each field; "Reset all" with confirm), **System** (info tiles, next runs, "Recompute universe stats" button per market with toast; 409 → "A run is already in progress").

- [ ] **Step 1: Write failing tests** — `SettingsTab` renders a field from a mocked schema, saving a changed value calls `putAdminSettings` with only that key, and a mocked 422 shows the field error text; `LogsTab` renders rows from mocked `getLogs` and expands a traceback on click.
- [ ] **Step 2:** `npm test` → FAIL. **Step 3:** Implement. **Step 4:** `npm test`, `npm run build` PASS (no chunk-size warning).
- [ ] **Step 5:** Commit `feat(frontend): admin page`.

---

### Task 7: README in English + end-to-end check

**Files:**
- Modify: `README.md` (English, plus an "Admin page" section), `backend/scripts/seed_demo.py` (demo log lines so the Logs tab has content)
- Test: `backend/tests/test_seed_demo.py` (assert `query_logs` non-empty after seed)

- [ ] **Step 1:** Add the failing assertion; run → FAIL; make seed write a few log records through `install_logging`; run → PASS.
- [ ] **Step 2:** Translate README.
- [ ] **Step 3:** Start the demo server against `frontend/dist`; Playwright screenshots of `/`, `/signal/<id>`, `/stats`, `/settings`, plus each Admin tab at 1440×900 and 390×844; inspect; fix any layout issues.
- [ ] **Step 4:** Full suites: `uv run pytest -q`, `uv run ruff check app scripts tests`, `npm test`, `npm run build`.
- [ ] **Step 5:** Commit `docs: English README; demo logs`; push.
