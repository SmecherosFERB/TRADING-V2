# Phase 1: Actions, Positions with SELL Signals, Risk Limits Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Show each signal as BUY / BUY ½ / WAIT / SKIP / EXPIRED with a concrete order, let the user record positions, raise SELL alerts on open positions, and enforce portfolio risk limits on read.

**Architecture:** A pure `engine/actions.py` derives actions (stored base action + read-time limits); `engine/positions.py` evaluates exit alerts from bars, filings and news; new `positions` / `position_alerts` tables and `/api/positions*` endpoints; the pipeline stores the base action and sector, and checks open positions after each run; the frontend gets action badges, an "Action needed" card, a Positions page and an "I bought this" form.

**Tech Stack:** existing.

**Spec:** `docs/superpowers/specs/2026-12-03-positions-actions-risk-design.md`

## Global Constraints
- Stored statuses (confirmed / watch / no_buy) and Stats stay unchanged; `action` is a new field, derived for old signals (confirmed → buy, watch → wait, no_buy → skip).
- Defaults: `risk.max_open_risk_pct` 6, `risk.max_positions` 8, `risk.max_per_sector` 2 (crypto = sector "Crypto"; unknown sector = no sector limit); resized BUY below 25% of normal size → WAIT; earnings alert within 2 trading days; time alert at `odds.max_bars` (20) bars held.
- Live signal = market's latest signal date, signal date within `odds.trigger_bars` sessions of today's last session, tracked outcome pending (or no outcome); otherwise EXPIRED.
- Limits allocate in score order (highest first). One open position per symbol+market; one position per signal.
- Alerts are stored, deduplicated by (position, kind, key), dismissable, never re-raised once dismissed.
- Best effort: news/filings failures → no news alert, no crash; tests offline.

## Review Focus
1. **Position added after the buy stop already triggered/expired, or with an entry far from the plan** → R and alerts use the position's own entry and initial stop; no crash. → Task 2 test.
2. **Stop moved above entry (trailing into profit)** → open risk counts 0 for that position, unrealised R still vs initial 1R. → Task 2 test.
3. **Same bad-news item seen on several runs** → one alert, not duplicates; dismissed stays dismissed. → Task 3 test.
4. **Two BUYs, budget for one** → the higher score keeps BUY (maybe resized), the other becomes WAIT with the limit reason. → Task 1 test.
5. **Closing a position** → its alerts disappear from "Action needed"; risk budget freed for BUYs on the next read. → Task 4 test.

---

### Task 1: Actions engine + stored base action + sector
**Files:** create `backend/app/engine/actions.py`; modify `app/engine/scoring.py` (`base_action`), `app/models.py` (`Signal.action: str | None = None`), `app/db.py` (migration column `action`, `get_signal`/`list_signals` return it, derived when null), `app/engine/pipeline.py` (store action; capture `context["sector"]` for shortlisted stocks via `Context.fetch_profile`, breaker after 3 failures), `app/defaults.yaml` + `app/settings_schema.py` (`risk.*` group "Portfolio risk"); tests `tests/engine/test_actions.py`, `tests/engine/test_scoring.py`, `tests/test_db.py`, `tests/engine/test_pipeline.py`.

**Interfaces:**
- Produces: `base_action(status: str, score: float, odds, regime_entries: str) -> Literal["buy", "buy_half", "wait", "skip"]` (watch with score ≥ confirm, positive odds and entries "reduced" → "buy_half").
- Produces: `apply_limits(signals: list[dict], positions: list[dict], settings: dict, today_session: dict[str, date]) -> list[dict]` in `engine/actions.py`; each returned signal gains `action_now: {"action": "buy"|"buy_half"|"wait"|"skip"|"expired", "qty": float, "risk_amount": float, "reasons": [str]}`. Rules: expired check first; then held-symbol → wait "already holding SYM"; then in score order: count limit, sector limit, risk budget (resize qty to fit; < 25% of normal → wait with "portfolio limit: X% of Y% risk already open").
- Produces: `open_risk(positions: list[dict]) -> float` (Σ max(0, entry − stop) × qty).

- [ ] **Step 1: failing tests** — `test_base_action_buy_half_in_reduced_regime`; `test_base_action_mapping` (confirmed→buy, low score watch→wait, no_buy→skip); `test_expired_after_trigger_window`; `test_already_holding_becomes_wait`; `test_two_buys_budget_for_one` (Review Focus 4: budget 6%, open risk 5.5%, two BUYs of 1% each → first resized to 0.5% risk, second WAIT with "portfolio limit"); `test_count_and_sector_limits` (8 open → WAIT "8 of 8 positions open"; 2 Technology open → Technology BUY waits, unknown-sector BUY not limited); `test_open_risk_floors_at_zero`; db `test_action_column_and_derived_for_old_signals`; pipeline `test_pipeline_stores_action_and_sector` (stub fetch_profile → context sector "Technology").
- [ ] **Step 2:** run → FAIL.
- [ ] **Step 3:** implement.
- [ ] **Step 4:** `cd backend && uv run pytest -q && uv run ruff check app scripts tests` → pass.
- [ ] **Step 5:** commit `feat: signal actions (BUY / BUY ½ / WAIT / SKIP / EXPIRED) with portfolio limits`.

### Task 2: Positions storage, API and metrics
**Files:** modify `backend/app/db.py` (tables `positions(id, signal_id UNIQUE, market, symbol, setup, sector, opened_at, entry, qty, initial_stop, stop, target, status, closed_at, exit_price, note, created_at)`, `position_alerts(id, position_id, kind, key, level, text, created_at, dismissed)`; functions below), `app/api.py` (endpoints), create `app/engine/positions.py` (metrics part); tests `tests/test_positions_api.py`, `tests/engine/test_positions.py`.

**Interfaces:**
- Produces db: `add_position(conn, signal: dict, entry: float, qty: float, opened_at: date, sector: str | None, note: str = "") -> int`, `list_positions(conn, status: str | None = None) -> list[dict]` (each with `alerts`: undismissed alerts), `update_position_stop(conn, pid, stop)`, `close_position(conn, pid, exit_price, closed_at)`, `get_position(conn, pid)`.
- Produces: `position_metrics(pos: dict, last_close: float | None) -> {"r_now", "pnl_now", "days_held"}` (1R = entry − initial_stop; closed → realised from exit_price); `positions_summary(closed: list[dict]) -> {"n", "win_rate", "avg_r", "total_pnl"}`.
- Endpoints: `GET /api/positions` → `{"open": [...], "closed": [...], "summary", "risk": {"open_risk", "open_risk_pct", "max_pct", "positions", "max_positions"}}`; `POST /api/positions` body `{signal_id, entry, qty, opened_at, note?}` (409 "Already holding SYM" / "Position already recorded for this signal"; 404 signal; 422 entry/qty ≤ 0); `PATCH /api/positions/{id}` `{stop}` (422 when stop ≤ 0); `POST /api/positions/{id}/close` `{exit_price, closed_at}`; `POST /api/positions/{id}/alerts/{alert_id}/dismiss`. Sector at add: signal context sector, else `fetch_profile` best effort.
- `GET /api/signals` and `/api/signals/{id}` add `action_now` (Task 1 `apply_limits` with open positions and settings).

- [ ] **Step 1: failing tests** — add/list/close round trip; duplicate symbol 409; `test_metrics_use_position_entry_and_initial_stop` (Review Focus 1: entry 11 vs plan 10.31, initial stop 8.85 → r_now for close 13.15 = 1.0); `test_trailed_stop_above_entry_zero_risk` (Review Focus 2); summary of closed positions; signals endpoint returns `action_now`.
- [ ] **Step 2:** run → FAIL.
- [ ] **Step 3:** implement.
- [ ] **Step 4:** backend suite + ruff → pass.
- [ ] **Step 5:** commit `feat: positions storage, API and metrics`.

### Task 3: SELL alerts (prices, filings, news, earnings) after each run
**Files:** modify `backend/app/engine/positions.py` (alerts), `app/db.py` (`add_alert` dedup, `dismiss_alert`), `app/engine/pipeline.py` (after outcomes: check open positions of the market), `app/api.py` (run a price-only check right after `POST /api/positions`), `app/export.py` (open position + alerts in the signal export); tests `tests/engine/test_positions.py`, `tests/engine/test_pipeline.py`, `tests/test_export.py`.

**Interfaces:**
- Produces: `price_alerts(pos: dict, bars: pd.DataFrame, max_bars: int) -> list[dict]` (kinds `stop_hit`, `target_hit`, `time_limit`; key = date of the bar; level "sell"); `news_alerts(pos: dict, filings: list | None, news: list | None, earnings: date | None, session: date) -> list[dict]` (kinds `offering` (level sell, reuses `classify_filings`, filed ≥ opened_at), `bad_news` (level review, veto-tag headline about the symbol published ≥ opened_at; key = title), `earnings` (level review, within 2 trading days; key = earnings date)). Alert dict: `{"kind", "key", "level", "text"}`; texts as in the spec ("SELL — stop hit", "SELL — 2R target reached", "SELL — 20-day time limit …", "SELL — share offering filed Jun 24", "Review — news: investigation — "…"", "Consider selling or tightening the stop — earnings in N days (gap risk)").
- `db.add_alert(conn, position_id, alert) -> bool` (False when (position, kind, key) exists, dismissed or not).
- Pipeline: `_check_positions(market, ctx, session)` uses ctx fetchers (filings, news, earnings) for each open position of the market, best effort; summary `position_alerts: n`.

- [ ] **Step 1: failing tests** — price alerts from synthetic bars (stop hit, target hit, 20 bars held); offering filed after opened_at → sell alert, before → none; bad-news headline → review alert; earnings in 1 trading day → review; `test_alerts_deduplicated_and_dismissed_stay_dismissed` (Review Focus 3); pipeline adds alerts for an open position; export lists the open position and its alerts.
- [ ] **Step 2:** run → FAIL.
- [ ] **Step 3:** implement.
- [ ] **Step 4:** backend suite + ruff → pass.
- [ ] **Step 5:** commit `feat: SELL alerts for open positions (prices, filings, news, earnings)`.

### Task 4: Frontend — actions, "I bought this", Positions page, Action needed
**Files:** create `frontend/src/components/ActionBadge.tsx`, `components/BuyForm.tsx`, `components/ActionNeededCard.tsx`, `pages/Positions.tsx`; modify `components/SignalsTable.tsx` (action badge + order line in table and phone cards), `pages/Today.tsx` (ActionNeededCard on top; filter chips become BUY / WAIT / SKIP over `action_now`), `pages/SignalDetail.tsx` (action + order summary, BuyForm or "Position open" link), `components/AppShell.tsx` (Positions nav item, icon `Briefcase`), `main.tsx` route `/positions`, `lib/api.ts`, `lib/types.ts`, `lib/labels.ts`; tests `ActionBadge.test.tsx`, `BuyForm.test.tsx`, `pages/Positions.test.tsx`, `ActionNeededCard.test.tsx`, update `pages/Today.test.tsx`.

**Interfaces:**
- Consumes: Task 1 `action_now`, Task 2/3 endpoints.
- ActionBadge labels: buy "BUY" (green), buy_half "BUY ½" (green outline), wait "WAIT" (amber), skip "SKIP" (red), expired "EXPIRED" (neutral). Order line: `Buy stop 10.31 · stop 8.85 · target 13.23 · 34 shares` (next-open entries: `Buy at next open · …`); WAIT shows its first reason.
- Positions page: risk meter (open risk % of max, positions n/max), open table (symbol, entry, last, R now, P&L, stop (editable), target, days, alerts with Dismiss), Close dialog (exit price, date), closed table, summary.
- ActionNeededCard: lists undismissed alerts of open positions, sell level first; hidden when none (Review Focus 5: closing a position removes its alerts).

- [ ] **Step 1: failing tests** — badge labels; BuyForm prefilled with plan entry/qty and posts `{signal_id, entry, qty, opened_at}`; Positions page renders risk "4.2% of 6%", an alert and Dismiss calls the API; Close posts exit price; ActionNeededCard lists sell alerts first and renders nothing without alerts; Today chips filter on action.
- [ ] **Step 2:** run → FAIL.
- [ ] **Step 3:** implement.
- [ ] **Step 4:** `npm test && npm run build` → pass; screenshots (desktop + phone) of Today, Signal, Positions checked by eye.
- [ ] **Step 5:** commit `feat(ui): actions, I bought this, positions page, action needed`.

### Task 5: Docs, live check, push
README (actions, positions, SELL alerts, risk limits); live: add a position on the scratch data, run, confirm alerts/limits on screen; full suites; push.
