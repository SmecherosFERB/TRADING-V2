# Strategy Lab, Short Signals & News-Gap Setup Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add exit modes, odds shrinkage and a market-state gate, measure them in a strategy lab with a pre-registered adoption rule, then add direction (long/short) through the app, two short setups and a news-gap long setup, measured before they go live.

**Architecture:** The simulator in `engine/odds.py` gains `mode` and `direction`; every caller (historical odds, universe stats, tracker, lab) passes the signal's stored exit mode/direction. Scoring/actions/positions/plan learn about shorts. `scripts/strategy_lab.py` replays setups per variant and period. New setups live in `engine/setups/`.

**Tech Stack:** existing.

**Spec:** `docs/superpowers/specs/2026-12-04-strategy-lab-shorts-gap-design.md`

## Global Constraints
- Defaults unchanged until the pre-registered rule (spec "Decisions" 1, 3) says otherwise: `plan.exit_mode: fixed`, `odds.shrink_k: 0`, `odds.require_positive_bucket: false`, new setups disabled.
- Values: `plan.trail_max_bars` 40, `plan.chandelier_atr` 3, partial = ½ at `odds.target_r` (2R) then stop → entry, rest exits on close below EMA20; `costs.short_daily` 0.0003; `plan.short_risk_mult` 0.5; gap_up: open ≥ 8% above prior close, volume ≥ 3× 50-day average, close in upper half; breakdown: close < prior 52-week low, volume > 1.5× 50-day avg, close in bottom 25% of range, SMA50 < SMA200; failed_rally: SMA50 < SMA200, SMA50 falling (vs 10 bars ago), close < SMA200, high touches EMA20/EMA50 (≥ 0.99×) from below with close below it, bearish candle (close < open, range position ≤ 0.5), ≥ 5% above prior 20-day low.
- Stored signals/outcomes are never rewritten; signals store `exit_mode` and `direction` (old rows: fixed/long).
- Same-bar ambiguity is always resolved against the trade (stop first); gaps through a stop exit at the open.
- Tests offline.

## Review Focus
1. **Old signals without exit_mode/direction** → tracked as fixed/long; API/UI/export unchanged for them. → Task 1/4 tests.
2. **Partial mode, same bar hits stop and target** → stop first, full loss. → Task 1 test.
3. **Short with a gap up through the stop** → exit at the open (worse than the stop), R < −1. → Task 1 test.
4. **Short position metrics and open risk** → R positive when price falls; open risk = (stop − entry) × qty. → Task 6 test.
5. **Changing plan.exit_mode** → only new signals use it; a live signal keeps tracking with its stored mode. → Task 1 test.

---

### Task 1: Simulator — exit modes and direction; stored exit mode
**Files:** `backend/app/engine/odds.py`, `app/models.py` (`TradeOutcome` states add "trail"; `Signal.exit_mode: str = "fixed"`, `Signal.direction: str = "long"`), `app/db.py` (columns `exit_mode`, `direction` with migration; `open_outcomes` returns them; `_signal_row` defaults), `app/engine/tracker.py`, `app/engine/pipeline.py` (store current `plan.exit_mode`), `app/defaults.yaml` + `settings_schema.py` (`plan.exit_mode` choice field, `plan.trail_max_bars`, `plan.chandelier_atr`, `costs.short_daily`); tests `tests/engine/test_odds.py`, `tests/engine/test_tracker.py`, `tests/test_db.py`.

**Interfaces:**
- `simulate_from_levels(after, entry_type, trigger, stop, target_r=2.0, max_bars=20, trigger_bars=3, cost=0.001, target=None, *, mode="fixed", direction="long", ema20=None, atr=None, trail_max_bars=40, chandelier_atr=3.0, short_daily=0.0) -> TradeOutcome`. `ema20`/`atr` are arrays aligned with `after` (required for trail modes). Short: trigger = sell stop (low ≤ trigger), stop above entry, target below, R = (entry − exit)/risk − costs − short_daily × bars. Modes per spec goal 1; `partial_trail` returns state "target" only if the rest also closes at target level; its trailing exit state is "trail".
- `_trades(...)` and `symbol_history(...)`/`setup_stats(...)` read `plan.exit_mode` and the setup's direction, and pass `ema20(close)`, `atr(bars)` slices.
- Tracker passes each row's stored `exit_mode`/`direction`.

- [ ] **Step 1: failing tests** — `test_fixed_mode_unchanged` (existing tests stay green); `test_partial_trail_half_at_2r_rest_on_ema20` (path: entry 100, stop 95, high 111 on bar 3, then closes fall below EMA20 at 104 → r ≈ 0.5·2 + 0.5·0.8 − cost); `test_partial_same_bar_stop_first` (Review Focus 2); `test_trail_ema20_exit`; `test_chandelier_trails_up_never_below_initial`; `test_short_fixed_stop_target` (entry 100, stop 105, target 90 → target hit gives +2R − costs − daily); `test_short_gap_through_stop_exits_at_open` (Review Focus 3); tracker `test_tracker_uses_stored_exit_mode` (signal stored fixed, setting changed to trail_ema20 → outcome computed fixed; Review Focus 5); db `test_exit_mode_direction_columns_default` (Review Focus 1).
- [ ] **Step 2:** run → FAIL. **Step 3:** implement. **Step 4:** `cd backend && uv run pytest -q && uv run ruff check app scripts tests` → pass. **Step 5:** commit `feat: exit modes and short direction in the simulator`.

### Task 2: Odds shrinkage, market-state gate, Brier score
**Files:** `backend/app/engine/scoring.py`, `app/engine/pipeline.py`, `app/engine/validation.py`, `app/defaults.yaml` + schema (`odds.shrink_k` int 0–200, `odds.require_positive_bucket` bool); tests `tests/engine/test_scoring.py`, `tests/engine/test_validation.py`, `tests/engine/test_pipeline.py`.

**Interfaces:**
- `blend_odds(symbol: OddsResult | None, setup: OddsResult | None, k: float) -> OddsResult | None` (w = n/(n+k); win_rate and expectancy blended; n = symbol n; `bucket` from setup); `pick_odds` uses it when `odds.shrink_k > 0`.
- Gate: in the pipeline, when `odds.require_positive_bucket` and the setup's bucket odds have n ≥ `odds.min_setup_cases` and expectancy ≤ 0, a would-be Confirmed becomes Watch with reason "This setup has lost money in this market state (… over N cases)" (action WAIT).
- `predict_walk_forward(rows, k: float = 0)` blends with the same rule when k > 0; `brier(pairs: list[tuple[float, bool]]) -> float | None`.

- [ ] **Step 1: failing tests** — blend weights (n=9, k=20 → w=9/29); k=0 keeps today's pick; gate turns Confirmed into Watch with the reason; walk-forward with k blends; brier of perfect/bad predictions.
- [ ] **Step 2–4:** as Task 1. **Step 5:** commit `feat: odds shrinkage, market-state gate, Brier score`.

### Task 3: Strategy lab (Phase 2 variants) + adoption
**Files:** create `backend/scripts/strategy_lab.py`; `docs/research/2026-12-04-strategy-lab.md`; `app/defaults.yaml` (only if the rule adopts something); tests `tests/test_strategy_lab.py`.

**Interfaces:**
- `run_lab(store, market, setups: list[str], variants: dict[str, dict], recent_years=3, bucket: str | None = None) -> list[dict]` rows `{variant, setup ("ALL" pooled + each), period ("older"|"recent"), n, win_rate, win_ci, expectancy, expectancy_ci, total_r, max_dd_r, profit_factor}`; `brier_by_k(store, market, setups, ks) -> dict[k, {"older", "recent"}]`; `adopt(rows, baseline="fixed") -> {"exit_mode": str, ...}` implementing spec decision 1 exactly; CLI writes a markdown report.

- [ ] **Step 1: failing tests** — on a tiny synthetic store: one row per variant/setup/period; `adopt` picks a mode only when it beats baseline in both periods and recent total R not lower; tie → higher recent expectancy.
- [ ] **Step 2–4:** as Task 1. Then run on the research cache, write the doc, apply adopted defaults (ledger them), rerun suites.
- [ ] **Step 5:** commit `feat: strategy lab and pre-registered adoption (phase 2 results)`.

### Task 4: Direction in plan, scoring, actions
**Files:** `backend/app/models.py` (`Candidate.direction = "long"`), `app/engine/setups/base.py` (class attr `direction`), `app/engine/plan.py` (`compute_stop(entry, level, atr, direction="long")`, `build_plan` short: stop above, target below, risk × `plan.short_risk_mult`), `app/engine/scoring.py` (`score_signal(..., direction)` mirrored; `decide_status(..., direction)` confirm needs regime entries "no" for shorts; `base_action` → "short" / "short_half" / "wait" ("market too strong for shorts")), `app/engine/actions.py` (risk per unit = |entry − stop|; short actions allocate like buys), `app/engine/pipeline.py` (pass direction, store it), `app/engine/context.py` (bearish tags do not veto shorts); tests `test_plan.py`, `test_scoring.py`, `test_actions.py`, `test_context.py`.

- [ ] **Step 1: failing tests** — short plan levels/size (half risk); mirrored score (weak RS scores high); short status/action per regime entries (no → SHORT, reduced → SHORT ½, yes → WAIT); dilution headline does not veto a short; limits allocate shorts with risk = stop − entry.
- [ ] **Step 2–4:** as Task 1. **Step 5:** commit `feat: short direction in plan, score, status and actions`.

### Task 5: New setups — breakdown, failed_rally (short), gap_up (long)
**Files:** create `backend/app/engine/setups/breakdown.py`, `failed_rally.py`, `gap_up.py`; modify `setups/__init__.py`, `app/defaults.yaml` (`setups.enabled` adds the three as false; params blocks), `settings_schema.py`, `app/export.py` (rule texts, check labels), `frontend/src/lib/labels.ts` (setup and check labels); tests `tests/engine/setups/test_breakdown.py`, `test_failed_rally.py`, `test_gap_up.py` with synthetic series helpers.

- [ ] **Step 1: failing tests** — each fires on its synthetic series with all checks true and the documented entry/stop level; does not fire on an uptrend (shorts) / a small gap or low volume (gap_up); disabled by default (`enabled_setups()` excludes them).
- [ ] **Step 2–4:** as Task 1. **Step 5:** commit `feat: breakdown, failed-rally and news-gap setups (disabled by default)`.

### Task 6: Positions and alerts for shorts and trailing exits
**Files:** `backend/app/db.py` (positions `direction`, `exit_mode` copied from the signal; migration), `app/engine/positions.py` (metrics and `open_risk` by direction; `price_alerts` mirrored for shorts; partial/trail alerts: "SELL HALF at 2R and move the stop to entry", "SELL — close below EMA20 (trailing exit)", chandelier "SELL — trailing stop X hit"), `app/engine/actions.py` (`open_risk` by direction), `app/api.py` (validation: short entry must be below the stop), `app/export.py` (direction in plan/position sections, "start on paper" for shorts); tests `tests/engine/test_positions.py`, `tests/test_positions_api.py`, `tests/test_export.py`.

- [ ] **Step 1: failing tests** — short metrics (entry 100, initial stop 105, last 95 → +1R, P&L +5×qty) and open risk (Review Focus 4); short stop alert when high ≥ stop; partial-mode alerts in order (half at 2R, then EMA20 close); API rejects short entry ≥ stop; export shows "Short" and "start on paper".
- [ ] **Step 2–4:** as Task 1. **Step 5:** commit `feat: short positions and trailing-exit alerts`.

### Task 7: Frontend for shorts and exit modes
**Files:** `frontend/src/components/ActionBadge.tsx` (short "SHORT", short_half "SHORT ½", rose/violet; order line "Sell short stop X · stop Y · target Z · N shares" / "Sell short at next open"), `components/BuyForm.tsx` ("I shorted this" for shorts), `pages/Today.tsx` (chip "Short"), `pages/Positions.tsx` + `components/TradeTables.tsx` (direction column/label), `pages/SignalDetail.tsx` ("start on paper" note for shorts; exit-mode line in the plan card), `lib/types.ts`, `lib/labels.ts`; tests update `ActionBadge.test.tsx`, `BuyForm.test.tsx`, `pages/Today.test.tsx`, `TradeTables.test.tsx`.

- [ ] **Step 1: failing tests** — short badges and order line; BuyForm label for shorts; Today chip Short counts/filters; trade tables show "Short".
- [ ] **Step 2–4:** `npm test && npm run build` → pass. **Step 5:** commit `feat(ui): short signals and exit modes`.

### Task 8: Lab for the new setups, enablement, docs, push
Run the lab for breakdown and failed_rally (bear sample: SPY below SMA200; and all days) and gap_up (all days); apply spec decision 3 / goal 10 exactly to set `setups.enabled`; append results to `docs/research/2026-12-04-strategy-lab.md`; README (exit modes, shorts, gap setup, lab results); full suites; screenshots; push.
