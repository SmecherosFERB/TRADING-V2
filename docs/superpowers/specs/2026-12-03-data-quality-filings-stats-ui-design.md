# Data quality, SEC filings, honest Stats and a modern interface — design

Date: 2026-12-03 · Status: approach approved in conversation ("OK START"); interface part delegated to Claude
("use a skill to make a more modern interface with better suited buttons"), based on a design critique.

## Why
The user wants the app to be more **correct, exact and trustworthy**, and nicer to use:
- price data is used without checks, so a bad bar can create a false signal or skew history;
- dilution is detected from headline keywords, which produced false vetoes (fixed, but still indirect);
- the Stats page cannot yet answer "can I trust the app's numbers?";
- the interface works but buttons are inconsistent, the phone layout is cramped, and the least-used action (Run)
  is the loudest element on every page.

## Goals
1. **Data quality (pandera).** Validate every symbol's daily bars before setups and odds use them.
2. **SEC filings without identity.** Use Nasdaq's per-company SEC filings list (form type + date; no name or email
   sent anywhere) to veto real share offerings and warn about shelf registrations. Insiders: separate open-market
   trades from grants/tax sales.
3. **Stats you can trust.**
   - quantstats performance summary from tracked signals + downloadable full HTML report;
   - out-of-sample table per setup: older years vs last N years vs live tracked signals;
   - calibration chart: predicted win rate (as the app shows it) vs what actually happened.
4. **Modern interface** with a consistent button system and a proper phone layout.

## Non-goals
SEC EDGAR direct access (requires the user's identity — rejected by the user), edgartools, AI sentiment,
light theme, new pages other than an Admin "Data quality" tab, chart redesign.

## Anti-goals
- Anything that sends the user's identity to an outside service.
- A calibration or out-of-sample view that flatters the app (e.g. predictions computed with future data).
- A UI rewrite that changes how pages work or loses existing features.

## Constraints
Free sources, best-effort (a failing source never blocks a run or the export), tests offline, defaults keep
trading behaviour except where stated (filing veto is new and on by default, like the other vetoes).

## Approaches considered
| Part | Considered | Picked | Why |
|---|---|---|---|
| Filings | edgartools / SEC direct; Nasdaq SEC-filings list; news keywords only | **Nasdaq filings list** | Same official filing data, no identity; SEC needs a name+email in every request. Keywords stay as fallback. |
| Data checks | hand-written checks; **pandera** | pandera | Chosen by the user; declarative schema, clear failure reports. |
| Performance | full quantstats HTML only; **metrics in the UI + HTML download** | metrics + download | Fits the existing Stats page; HTML report for depth. |
| Calibration | live signals only; **historical walk-forward + live** | walk-forward + live | Only a few live signals have closed; walk-forward answers now without look-ahead. |
| Interface | adopt a UI kit (e.g. shadcn/ui); **refine the existing Tailwind components into a small design system** | refine | Same look and stack, far less churn, every page keeps working. |

## Design

### A. Data quality
- `app/quality.py`: a pandera `DataFrameSchema` for daily bars (index: unique, increasing dates; open/high/low/close
  > 0, not null; high ≥ max(open, close); low ≤ min(open, close); volume ≥ 0).
  - **Errors** (any of the above): the symbol is skipped for this run (no signal, not used in universe stats).
  - **Warnings** (kept, listed): a daily move larger than `quality.max_move` (stocks 0.6, crypto 0.9) — possible
    unhandled split or bad tick; last bar more than `quality.stale_days` (5) trading days before the session.
- Checks run in the pipeline right after bars are loaded/updated, on the **cleaned** bars (after `clean()`, which
  already drops rows with missing prices), with a relative tolerance of 0.5% on the high/low consistency checks
  (adjusted prices can leave `high` a hair below `close`). Errors count only in the last 300 bars (the window the
  setups read); the same problems in older history are warnings (they only affect history statistics).
  *Claude's call.*
- A symbol with an error is excluded from setups, universe statistics and relative-strength ranking for that run.
  Open tracked outcomes for it keep updating (the tracker reads the store). **Benchmarks are never skipped**: a
  benchmark with an error is used anyway and logged as a warning, so the regime and market-state buckets still work.
  *Claude's call.*
- New table `data_issues(run_id, market, symbol, check, severity, detail, first_date)`; Admin → **Data quality**
  tab lists the latest run's issues per market (symbol, check, severity, detail), with counts in the run summary.
- Builder's call: exact pandera API usage (lazy validation to collect all failures).

### B. SEC filings (via Nasdaq) and insiders
- `fetch_filings(symbol) -> list[{form, filed: date, period}]` from
  `api.nasdaq.com/api/company/{SYM}/sec-filings?limit=40&sortColumn=filed&sortOrder=desc` (5 s timeout,
  no retries; shape change raises → unavailable).
- Pipeline (stocks shortlist, same place as the dilution news): fetch filings; own 3-failure breaker.
- Rules (filed date between signal date − window and signal date + 1 day, inclusive):
  - **Offering** forms `424B4, 424B5` within `news.filing_offering_days` (30) → veto
    `"Filing: 424B5 (share offering) filed Jun 24"` (switch `news.veto_enabled.filing`, default on).
  - **424B2 is ignored** (structured notes and bond deals: JPM files ~64 in 6 months, Apple's are bond offerings).
  - **Frequent filers**: if the company filed more than 3 forms starting with `424B` in the last 90 days, it runs a
    notes/debt programme; its 424B4/424B5 are shown as information, not a veto. *Claude's call, from live data.*
  - **Shelf / resale** forms `S-3, S-3ASR, S-1, F-3, F-1, 424B3` (and their `/A`) within `news.filing_shelf_days` (90)
    → warning on the Signal page and export ("Shelf registration S-3ASR filed Nov 12 — the company can sell new
    shares"), never a veto; frequent filers get no shelf warning for 424B3.
  - When filings were loaded, the headline-keyword **dilution** veto is not applied (filings are the authority);
    when filings are unavailable, the keyword veto applies as today.
- `context["filings"]`: filings of the last 90 days (≤ 10); `"filings"` in `unavailable` when the source failed.
- News & sentiment card gets an "SEC filings" block; export lists filings in News & sentiment.
- Insiders: each trade gets `open_market: bool` (`type` ∈ {"Buy", "Sell"}); card and export show grants, option
  exercises and tax dispositions greyed / labelled "not an open-market trade".

### C. Stats
- **C1 Performance (quantstats).** Daily portfolio returns from closed tracked outcomes: each trade adds
  `r × effective_risk_pct / 100` on its exit date. "Taken" signals = the same set the existing `/api/stats` headline
  uses (closed confirmed + watch signals, vetoed signals excluded) — also for live out-of-sample and live
  calibration. *Claude's call.* (effective risk from the stored sizing; fallback current settings).
  `GET /api/stats/performance?market=&setup=` → total return, max drawdown, Sharpe, Sortino, profit factor,
  longest win/loss streak, best/worst trade (R), monthly returns table, `n`. Needs ≥ 5 closed trades, otherwise
  `{"enough": false, "n": k}`. `GET /api/stats/report.html` → quantstats HTML report download (no benchmark, no
  network; matplotlib Agg). The page states that returns assume every signal was taken at its stored risk.
- **Shared trade list.** Universe-stats recompute (`setup_stats`) also returns per-trade rows
  `(symbol, signal_date, exit_date, r, predicted)` where `predicted` is the walk-forward prediction below; from them
  it computes and stores per market/setup a `validation` record (new table) — no extra pass over the data.
- **C2 Out-of-sample.** Per setup: older years (start → today − `validation.recent_years` (3)), last 3 years,
  live tracked (closed outcomes): n, win rate (Wilson range), expectancy (range). The page explains: the rules were
  written in 2026, so all backtest years are partly in-sample; the last-3-years split is a robustness check and
  **live tracked signals are the true out-of-sample test**.
- **C3 Calibration.** Prediction = what the app would have shown at that time, using only trades that had already
  **exited** before the signal date, mirroring the live logic: the symbol's own win rate over the previous
  `odds.max_years` if it had ≥ `odds.min_cases` (10) such trades; else the setup's universe win rate in the same
  market-state bucket (benchmark above/below its SMA200 on the signal date) if that has ≥ `odds.min_setup_cases`
  (30) prior trades, else all states if ≥ 30; else no prediction (excluded).
  Buckets by predicted win rate: <30, 30–40, 40–50, 50–60, 60–70, ≥70%; per bucket: n, mean predicted, actual win
  rate, Wilson range. Live: closed tracked signals, predicted = the odds the score used (`pick_odds` on stored
  odds). Chart (Recharts): x = predicted, y = actual, diagonal "perfect" line, range bars, dot size by n; table
  below; plain-language verdict per bucket ("overestimates by 18 points").
- `GET /api/stats/validation?market=` returns both; empty → "computed at the next universe-stats refresh"
  (Admin → System → Recompute exists).

### D. Interface (from the design critique)
- **Button system** in `components/ui`: `Button` variants `primary` (emerald, for confirming: Save, Add event),
  `secondary` (outlined), `ghost`, `danger`; sizes `sm` (32 px) / `md` (36 px), 40 px minimum hit area on phones;
  `IconButton` (required label, tooltip); `ToggleChip` (pressed state, coloured dot, optional count); visible focus
  ring on all. All hand-styled `<button>`s move to these.
- **Run control**: secondary style, label "Run" + market menu; while running a compact status pill
  ("Running stocks…") replaces the spinner-only button; on phones icon + "Run".
- **Navigation**: icons + labels at the top on desktop; fixed bottom tab bar with icons on phones.
- **Today**: market Segmented + status ToggleChips with dots and counts (one filter row); on phones signals render
  as cards (symbol, status, score, setup, entry/stop, history, expectancy) instead of the clipped table.
- **Regime card**: whole header toggles details, with a visible "Details" control.
- **Signal page**: header actions grouped (Download .md as secondary); chart "Signal" marker no longer covers
  price-line labels.
- **Polish**: rounded-2xl cards with a subtle top-light gradient and ring, secondary text zinc-400 (contrast),
  consistent spacing, primary button soft glow. Colours keep their meaning (green/amber/red).

## Left to the builder
pandera API details; Nasdaq filing-form normalisation (case, spaces, `/A`); quantstats function choice per metric;
chart styling details; exact component markup; responsive breakpoints; wording.
