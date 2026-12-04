# Phase 2 (strategy lab) and Phase 3 (short signals, news-gap setup) — design

Date: 2026-12-04 · Status: approved in conversation ("OK START PHASE 2 AND PHASE 3"); the how was handed to Claude.
Built in order: Phase 2, then Phase 3.

## Why
The user wants real profit, not more labels. Measured so far: the setups have a small positive edge (+0.07R to +0.18R
per trade, 10 years, 317 stocks); exits are a fixed 2R target that cuts big winners short; a stock's own short history
("78% on 9 cases") is noise yet feeds the score; nothing restricts a setup to the market states where it works; the
app cannot profit from falling markets; and news only ever blocks signals. Phase 2 measures and switches on what
improves results; Phase 3 adds short signals and one news-driven long setup, also measured before they go live.

## Goals — Phase 2
1. **Exit modes** (one setting, `plan.exit_mode`, used everywhere: historical odds, universe stats, validation,
   tracking of live signals, position alerts, trade plan, export):
   - `fixed` (today, default until the lab says otherwise): stop, 2R target, close after 20 bars.
   - `partial_trail`: sell half at 2R, move the stop on the rest to entry (breakeven), exit the rest on a close below
     EMA20 or after `plan.trail_max_bars` (40). R = ½·2R + ½·R(rest) − costs.
   - `trail_ema20`: no target; exit on a close below EMA20 (or the initial stop), max 40 bars.
   - `chandelier`: trailing stop = highest high since entry − 3 × ATR(14) (never below the initial stop), max 40 bars.
2. **Odds shrinkage** (`odds.shrink_k`, 0 = off): a symbol's win rate and expectancy are blended with the setup's
   universe numbers: w = n / (n + k). The blended odds feed the score and status, and the walk-forward calibration uses
   the same blend, so the Stats calibration chart measures what the app shows.
3. **Market-state gate** (`odds.require_positive_bucket`, default off): a setup only gets BUY when its universe history
   in today's market state (benchmark above/below SMA200) has positive expectancy over ≥ 30 cases; otherwise WAIT
   ("this setup has lost money in this market state").
4. **Strategy lab**: `backend/scripts/strategy_lab.py` replays every setup over a bar cache for each variant (exit
   modes; shrink k ∈ {0, 10, 20, 40}; gate on/off) and reports, for older years and the last 3 years separately:
   cases, win rate (95% range), expectancy (95% range), total R, max drawdown (R), profit factor; for shrinkage the
   calibration error (Brier score). Results go to `docs/research/2026-12-04-strategy-lab.md`.
5. **Pre-registered adoption rule** (decided before seeing results, to avoid fitting to history): a variant becomes
   the default only if, against today's baseline, its expectancy is higher in **both** the older and the recent period
   **and** its total R in the recent period is not lower; shrinkage is adopted for the k with the lowest recent Brier
   score if that beats k = 0. Everything else stays available as an opt-in setting. The user is told exactly what was
   switched on and why.

## Goals — Phase 3
6. **Direction (long/short) through the whole app**: candidates, trade plan (stop above entry for shorts), simulator,
   historical odds, tracker, positions ("I shorted this"), SELL/COVER alerts (stop hit = high ≥ stop), portfolio risk,
   export and UI. Short costs: `costs.short_daily` (default 0.0003 = 0.03%/day for stock borrow and crypto funding) on
   top of the round-trip cost.
7. **Two short setups**:
   - `breakdown`: close below the prior 52-week low on volume > 1.5× the 50-day average, closing in the bottom 25% of
     the day's range, in a downtrend (SMA50 < SMA200). Entry: next open (short). Stop: above the last 10 bars' high
     (ATR limits as for longs). Target 2R below.
   - `failed_rally`: downtrend (SMA50 < SMA200, SMA50 falling, close < SMA200), a rally into EMA20/EMA50 from below
     that fails with a bearish candle (close < open, close in the lower half), at least 5% above the prior 20-day low.
     Entry: sell stop just below the signal day's low. Stop: above the last 3 bars' high.
8. **Short actions**: **SHORT** when the market regime allows no new long entries, **SHORT ½** when it allows reduced
   entries, **WAIT** ("market too strong for shorts") when it allows full entries; vetoes, history and portfolio
   limits apply as for longs. Short signals are labelled "start on paper" in the UI and export.
9. **News-gap setup** (long, `gap_up`): the day's open ≥ 8% above the prior close, volume ≥ 3× the 50-day average,
   close in the upper half of the day's range (a catalyst day, usually earnings or major news). Entry: buy stop just
   above the gap day's high. Stop: the gap day's low (ATR limits apply). The signal shows the earnings date / dated
   headlines for the gap day when available.
10. **Measured before going live**: the lab also reports the three new setups; each is enabled by default only if
    its expectancy is positive in both periods with ≥ 100 cases in the recent period (same pre-registered spirit);
    otherwise it ships disabled and can be switched on in Admin → Settings.

## Decisions settled for the builder (Claude's calls, fixed before any lab result is seen)
1. **Adoption granularity**: one global default per variant, judged on all long setups pooled (stocks). One factor at a
   time, in this order: exit mode (each mode vs `fixed`; if several pass, the highest recent-period expectancy wins),
   then shrinkage k and the market-state gate, each measured under the exit mode adopted in the first step. Crypto
   is not measured (no cached crypto history); it uses the same defaults.
2. **Data**: the 322-stock research cache already downloaded in this project's scratch area (10 years, daily) is the
   lab's data; the lab runs in this delivery and its numbers go to the research doc.
3. **Short sample**: shorts are measured where the app would act on them — days when the benchmark (SPY) is below its
   SMA200 — and also reported for all days. Enabled by default only if expectancy is positive in both periods of the
   bear sample with ≥ 100 cases overall and ≥ 30 in the recent period (bear periods are rare).
4. **Short score**: same 0–100 scale, mirrored: relative strength rewards weakness (1 − percentile), the regime
   component uses (100 − regime score), sentiment adds nothing; Confirmed needs score ≥ 70, positive history and a
   regime with no new long entries.
5. **Short sizing and budget**: shorts count against the same portfolio limits (a recorded short is real money).
   Risk per short = risk per trade × `plan.short_risk_mult` (0.5) — squeeze/gap risk; never more than half size.
6. **Vetoes for shorts**: earnings and catalyst-calendar vetoes apply (gaps hurt both ways); bearish news tags
   (dilution, investigation, hack, delisting) do **not** veto shorts.
7. **Partial exits for positions**: alerts only ("SELL HALF at 2R and move the stop to entry", then "SELL the rest —
   close below EMA20"); no half-sale bookkeeping in this phase. A position follows the exit mode stored on its signal.
8. **Shrinkage with k > 0** replaces the `odds.min_cases` cut-off: odds used = blend of the symbol's history with the
   setup's universe odds (market-state bucket, else all states) at every n (n = 0 → universe). The walk-forward
   predictor uses the identical blend.

## Non-goals
Options, leverage, intraday strategies, machine-learning models, broker integration, automatic parameter tuning
beyond the listed variants.

## Anti-goals
Overfitting (choosing whatever looks best on all history), shorts presented as safe, silent changes of trading rules.

## Constraints
Defaults keep today's behaviour until the lab's pre-registered rule says otherwise; stored signals and their tracked
outcomes are never rewritten (a changed exit mode applies to new signals; each signal stores the exit mode it was
planned with). Tests offline. Free data only.

## Approaches considered
| Part | Considered | Picked | Why |
|---|---|---|---|
| Testing variants | ad-hoc notebook; vectorbt; **extend our own simulator + lab script** | own simulator | Same rules as the live app (costs, gaps, same-bar stop-first); results transfer directly. |
| Shorts | mirror prices (1/p trick); **explicit direction in every layer** | explicit direction | Correct costs, stops and R; readable code and UI. |
| Choosing winners | best on full history; **pre-registered rule on older + recent split** | pre-registered | Avoids picking noise; consistent with the out-of-sample work. |
| News setup | needs historical earnings dates; **price/volume gap (catalyst proxy)** | gap proxy | Testable on free data; live signals still show the actual news. |

## Left to the builder
Code structure of the simulator refactor, lab output formatting, UI wording and colours for SHORT, exact chart markers.
