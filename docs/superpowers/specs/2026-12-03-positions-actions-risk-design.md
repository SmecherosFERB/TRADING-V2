# Phase 1: clear actions (BUY / WAIT / SKIP), my positions with SELL signals, portfolio risk limits — design

Date: 2026-12-03 · Status: phase approved in conversation ("OK START PHASE 1"). Phases 2 (strategy lab: exits, regime
filter, odds shrinkage) and 3 (short setups, earnings-gap setup) come later and are out of scope here.

## Why
The user wants concrete instructions instead of a page of "Watch", and wants the app to tell them when to **sell**
what they bought, including when the news turns against a position. As a trader's priority, the account must also be
protected from stacked losses (too much open risk, too many positions in one sector).

## Goals
1. **Actions instead of statuses.** Every signal gets an action:
   - **BUY**: today's Confirmed → full size.
   - **BUY ½**: would be Confirmed (score ≥ confirm threshold, positive history, no veto) but the market regime allows
     only reduced entries — the plan already halves the risk; the label now says so.
   - **WAIT**: everything else that is Watch today, with the exact missing condition(s) (score below threshold,
     history sample too small, portfolio limit reached).
   - **SKIP**: today's No buy (veto, no-entry regime, negative history).
   The order is always concrete: "Buy stop 10.31 (valid 3 days) · stop 8.85 · target 13.23 · 34 shares".
   Stored statuses (confirmed / watch / no_buy) stay unchanged so Stats and tracking keep working; the action is a new
   field, derived for old signals.
2. **My positions.** On a signal page, "I bought this" records a position (entry price, quantity, date — prefilled
   from the plan; editable). A Positions page lists open positions (last close, unrealised R and P&L, stop, target,
   days held, SELL alerts) and closed ones (exit, R, P&L), with a summary of the user's own results.
   "Close position" records the exit price/date. Manual positions without a signal are out of scope.
3. **SELL signals** for open positions, checked after every run of that market (and right after a position is added):
   - **Stop hit** (a low at or below the stop since entry) → "SELL — stop hit".
   - **Target reached** (a high at or above the target) → "SELL — 2R target reached".
   - **Time limit**: held ≥ `odds.max_bars` (20) trading bars → "SELL — 20-day time limit (the history the odds come
     from exits here)".
   - **Bad news** since entry: a share-offering filing (424B4/424B5, same rules as the filing veto) or a headline with a
     veto tag about the symbol (dilution, investigation; crypto: hack, delisting) → "SELL — share offering filed Jun 24"
     / "Review — news: investigation — "<headline>"".
   - **Earnings soon** (stocks): report within 2 trading days → "Consider selling or tightening the stop — earnings in
     N days (gap risk)".
   Alerts show on the Positions page, as an "Action needed" card at the top of Today, and in the export of that signal.
4. **Portfolio risk limits** (Admin settings, defaults): total open risk ≤ `risk.max_open_risk_pct` (6% of capital),
   open positions ≤ `risk.max_positions` (8), positions per sector ≤ `risk.max_per_sector` (2; crypto counts as one
   sector "Crypto"). Open risk = Σ (entry − stop) × quantity of open positions. Applied when the page is read (positions
   change between runs): a BUY whose normal size would exceed the remaining risk budget is resized to fit; if that is
   less than a quarter of the normal size, or a count/sector limit is reached, the action becomes **WAIT** with the
   reason ("portfolio limit: 5.4% of 6% risk already open"). The Positions page shows the risk used.

## Decisions settled for the builder (Claude's calls)
1. **Several BUYs at once**: limits are allocated in score order (highest first). Each BUY uses a position slot, a
   sector slot and risk budget before the next is sized; lower-ranked ones are resized or become WAIT. Following every
   instruction can never exceed the limits.
2. **Stop and target of a position** are copied from the signal; the **stop is editable** (tighten or trail at the
   broker, then update it here); the target stays the signal's target. 1R = entry − initial stop (both stored);
   open risk uses the current stop (floored at 0 when the stop is above entry).
3. **Alerts are stored** (one per position + kind + event, no duplicates on later runs) and stay until the position is
   closed. Every alert can be dismissed ("Keep position"); a dismissed alert does not come back.
4. **Already holding the symbol**: a new BUY for it becomes WAIT ("already holding ABSI"). One open position per
   symbol and market; one position per signal.
5. **Only live signals get BUY**: signals from the market's latest session whose buy stop is still inside the
   trigger window and whose tracked outcome is still pending. Older ones show **EXPIRED** (or their outcome); limits
   apply only to live ones.
6. **Sector**: captured in the run for shortlisted stocks (TradingView profile, best effort) into the signal context;
   a position stores its sector when added (signal context, else a best-effort lookup). Unknown sector = no sector
   limit for that stock (total risk and position count still apply).

## Non-goals
Broker integration or order placement, short selling (phase 3), changing entry/exit rules (phase 2), push
notifications, manual positions without a signal, partial closes.

## Constraints
Defaults keep today's signal generation unchanged; the action and limits only change how signals are presented and
sized on read. Tests offline. Free sources only. News/filings for open positions reuse the existing fetchers and
breakers (best effort; unavailable → no news alert, never a crash).

## Approaches considered
| Part | Considered | Picked | Why |
|---|---|---|---|
| Actions | rename statuses in the database; **new derived action field** | derived field | Keeps Stats/tracking history comparable; old signals still get an action. |
| Exit checks | only when a page is opened; **after each run + on add** | after each run | News/filings need the run's fetchers; prices are fresh after the run. |
| Risk limits | at signal time (stored); **at read time** | read time | Positions are added/closed between runs; the limit must reflect now. |
| Positions | free-form portfolio; **positions linked to signals** | linked | Plan, stop, target and setup come with the signal; simplest correct start. |

## Left to the builder
Table and endpoint naming, exact layout of the Positions page and the "Action needed" card, wording, how the bottom
navigation fits a fifth tab.
