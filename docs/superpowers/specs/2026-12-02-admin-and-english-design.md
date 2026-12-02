# Admin page + English UI — design

Date: 2026-12-02 · Status: approved in conversation (user: "DA", plus "translate the whole app to English")

## Why

The user runs TRADING-V2 on a home server (local network only) through Dockge. Today errors are only
visible in the container console, and every threshold lives in `backend/app/defaults.yaml` inside the
image (lost on rebuild). The user wants one place to (1) see full logs and errors and (2) tune the
program without touching files. They also asked for the whole app to be in English "to make it easier".

## Goals

- An **Admin** page (nav button) with: logs, detailed runs, data sources, advanced settings, system info.
- Logs captured by the app itself, filterable (level, market, run, text search), auto-refreshing while
  a run is active, full tracebacks for errors, `.txt` export, 30-day retention.
- Advanced settings editable from the UI, validated, each with a short explanation and
  "Reset to default"; stored as overrides on top of `defaults.yaml` so they survive rebuilds.
- Whole app in English: all UI copy, backend-generated text shown in the UI (regime component details,
  signal reasons, API error messages), number/date formatting `en-US`, README.

## Non-goals / anti-goals

- No authentication (local network only — user confirmed). Anti-goal: anything that requires the Docker
  socket inside the container.
- No new trading features; existing behaviour unchanged unless a setting is changed.
- No i18n framework / language switcher (single language: English). YAGNI.

## Approaches considered

| Approach | Verdict |
|---|---|
| **Logs in an SQLite table, settings as DB overrides merged over defaults.yaml** | **Chosen** — filterable, survives rebuilds, no new infrastructure |
| Read `docker logs` from inside the container | Rejected — needs the Docker socket (root on the host) |
| Rotating log file only | Rejected — hard to filter/search from the UI |

## Design

### Logs
- A `logging.Handler` writes records (ts UTC, level, logger, message, market, run_id, traceback) to a
  `logs` table in the existing SQLite DB. Installed at app start; captures app loggers plus
  uvicorn/apscheduler warnings and errors. Root level INFO.
- Run context: the pipeline tags records with `market` and `run_id` (context variable set by
  `run_market`), so logs can be filtered per run.
- The pipeline logs: run start/end with summary, universe source, per-symbol fetch failures (warning, with
  error text), regime inputs unavailable (warning), each stored signal (info), unhandled exceptions
  (error with traceback). Source failures are logged once per source per run.
- Retention: rows older than 30 days are deleted at app start and after each run.
- API: `GET /api/admin/logs?level=&market=&run_id=&q=&before_id=&limit=` (newest first, paginated by id),
  `GET /api/admin/logs/export?…` (text/plain).

### Advanced settings
- A schema in the backend (`app/settings_schema.py`) lists each editable setting: dotted key into
  `defaults.yaml`, group, label, help text, type (int/float/bool/time), min, max, unit. The frontend renders
  the form from `GET /api/admin/settings` (schema + current value + default) — no duplicated limits.
- Overrides stored in the `settings` table under key `overrides` (flat dotted keys).
  `get_param` merges overrides over defaults (cache invalidated on save). Crypto-specific values are
  separate schema entries pointing at `crypto_overrides.*`.
- `PUT /api/admin/settings` validates every key against the schema (422 with per-field messages);
  `DELETE /api/admin/settings/{key}` resets one; `DELETE /api/admin/settings` resets all.
- Initial set: schedule times (stocks NY time, crypto UTC); universe (min price, min dollar volume,
  crypto top N, symbol limit 0 = none); setups enabled (4 toggles) and main thresholds (high52 volume
  multiple, momentum min return stocks/crypto, VCP max last contraction stocks/crypto, pullback min depth);
  plan (min/max ATR stop multiple, max position %); tracking (max holding bars, target R, min cases symbol /
  universe); scoring (confirm/watch thresholds, 5 weights); costs (stocks/crypto).
- Side effects: schedule changes re-register the scheduler jobs immediately; changes to setup, plan,
  odds or cost keys mark setup stats stale so the next run recomputes them. Disabled setups are skipped
  by the pipeline. `TV2_UNIVERSE_LIMIT` env still wins over the symbol-limit setting.

### System
- `GET /api/admin/system`: app version (git commit baked at build if available, else "dev"), data dir
  size, DB size, cached symbols per market, setup-stats last update per market, next scheduled run times.
- `POST /api/admin/setup-stats/recompute?market=` marks stats stale and starts a run for that market
  (409 if one is running).

### Admin page (frontend, route `/admin`)
Tabs: **Logs** (filters, auto-refresh every 3 s while a run is active, expandable tracebacks, Export),
**Runs** (full summary per run, failed-symbol list, error), **Sources** (status + last error),
**Settings** (grouped form, per-field reset, Save, Reset all), **System** (info + recompute button).

### English
- Replace all Romanian copy in `frontend/src` and backend user-facing strings; `Intl` locale `en-US`
  (e.g. `+0.9R`, `60,430`, `61%`). Labels: Confirmed / Watch / No buy; Risk-on / Neutral / Cautious /
  Risk-off; entries Allowed / Reduced / No new entries; outcome Waiting for entry / In progress /
  Target hit / Stop hit / Expired / Not triggered.
- Regime zone values stored in DB become English for new runs; the stats "by regime" table maps old
  Romanian zone names to English for display.
- README translated to English.

## Left to the builder
Exact log message wording, table indexes, pagination size (default 200), component layout details.
