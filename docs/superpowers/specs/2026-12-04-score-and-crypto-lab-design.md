# Score validation (1) and crypto lab (2) — design

Date: 2026-12-04 · Status: approved in conversation ("1 THEN 2"); the how was handed to Claude.

## Why
The 0–100 score decides BUY vs WAIT, but its weights (setup quality 30, relative strength 20, history 25, liquidity 10,
market regime 15) and the Confirmed threshold (70) were set by judgement and never measured. And every lab result so far
comes from stocks; crypto runs on rules that were tested only on stocks.

## Goals
1. **Score lab** (`backend/scripts/score_lab.py`): rebuild each component of the score for every historical trade, as
   of its signal date and without look-ahead, and measure what predicts results:
   - **setup quality**: the candidate's quality (as today);
   - **relative strength**: 63-day return percentile across the universe on that date (as today);
   - **history**: the expectancy the app would have used — walk-forward, blended exactly like the live odds
     (k = `odds.shrink_k`, universe prior by market state, then all states);
   - **liquidity**: 20-day average dollar volume vs the `scoring.liquidity` thresholds (as today);
   - **market**: a proxy — the benchmark trend score (`regime_stocks.trend_score` on SPY / BTC up to that date),
     because breadth/VIX history is not available; sentiment is not available historically (0).
   Report per component and for the total score: expectancy and win rate by quintile, older years vs last 3 years,
   rank correlation with R; and expectancy for score ≥ 70, 50–69, < 50.
2. **Pre-registered rule for new weights** (fixed before any result is seen): new weights are fitted on the **older**
   period only — each component's weight ∝ its positive top-minus-bottom-quintile expectancy spread (components with no
   positive spread get 0), scaled to the same 100 total — and **adopted only if**, in the **recent** period, (a) the top
   30% of trades by the new score has higher expectancy than the top 30% by today's score **and** (b) the rank
   correlation of the new score with R is higher. Otherwise today's weights stay. The Confirmed/Watch thresholds stay
   unchanged in this step (reported only).
3. **Crypto lab**: download daily history for the crypto universe (top 100, existing providers) into the research cache,
   then run the strategy lab (exit modes, shrinkage, gate) and the score lab on crypto with the **same pre-registered
   rules**, benchmark BTC. Anything that passes is applied only to crypto (through `crypto_overrides`); stocks keep
   their settings.
4. Results and decisions go to `docs/research/2026-12-04-score-and-crypto.md`; README updated.

## Non-goals
Machine-learning weight fitting, changing the thresholds, new setups, intraday data.

## Constraints
Same simulator and rules as the live app (exit mode, costs, odds blend); no look-ahead (every input uses data up to the
signal date; walk-forward priors use only trades that exited before it). Defaults change only by the rules above. Tests
offline (synthetic data).

## Approaches considered
| Part | Considered | Picked | Why |
|---|---|---|---|
| Weights | regression / ML fit; equal weights; **quintile-spread weights fitted on older years, tested on recent** | quintile spread | Simple, robust to outliers, interpretable; honest out-of-sample test. |
| Market component | rebuild the full regime (needs breadth/VIX history); drop it; **benchmark trend proxy** | trend proxy | Uses data we have; labelled as a proxy. |
| Crypto settings | change global defaults; **crypto-only overrides** | crypto overrides | Stocks keep their measured settings. |

## Decisions settled (after the builder check, before any result)
1. **The labs run in this delivery**: stocks from the existing research cache (317 stocks, 10 years); crypto is
   downloaded best-effort through the app's providers (with their fallbacks). If a download fails, the scripts and
   tests still ship and the report says what could not run.
2. **Scope of weights**: `scoring.weights` (and `plan.exit_mode`, `odds.shrink_k`, `odds.require_positive_bucket`)
   are read per market. New stock weights apply to stocks only; crypto keeps today's weights (pinned in
   `crypto_overrides`) unless the crypto score lab adopts its own. The crypto baseline is today's weights.
3. **Quintiles with ties**: trades are ranked with ties averaged, then cut into 5 equal-count groups by rank; tied
   values never split across groups (equal values go to the same group, so groups can be unequal). A component with
   fewer than 2 distinct groups gets spread 0 → weight 0.
4. **Which trades are scored**: only trades the app could have acted on — those whose walk-forward history expectancy
   (the odds the app would have shown) is above 0. Trades with no history yet count as "no data" and are kept
   (the live app shows them as Watch, not No buy).
5. **What ships**: exactly the weights fitted on the older period (no refit on all years), rounded to whole numbers
   that sum to 100.

## Left to the builder
Code structure, report layout, how the crypto download is throttled.
