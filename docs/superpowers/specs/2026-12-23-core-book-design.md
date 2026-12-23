# Core book: a new engine for the parts that don't earn (2026-12-23)

## Why
From the whole-account test (2017-12 → 2026-12): the multi-asset trend (30% of the capital, the largest share) had a
Sharpe of 0.56 in the last 3 years against SPY's 1.09; stock momentum bursts made +0.02R a trade (308 trades); idle
cash earned nothing. The recent lead over SPY was 1.10 vs 1.09 and vanished at doubled costs (G12).

## The new engine (settings from the literature, fixed here before any run; nothing is tuned)
Package `app/engine/corebook/`. Every sleeve is a function from closes to target weights; one simulator and one live
view use the same functions. Decided at a close, traded at the next close. Money not invested sits in T-bills (BIL).
- **trend** (Moskowitz, Ooi & Pedersen 2012; Hurst, Ooi & Pedersen 2017), weekly. SPY EFA EEM TLT IEF GLD DBC VNQ BTC
  ETH. Score = the share of the 21/63/126/252-day returns that are positive. Raw weight = score × min(1, 15% ÷ 63-day
  volatility). Scaled up or down to 12% portfolio volatility (63-day covariance), 30% cap per asset, never over 100%.
- **equity** (Moreira & Muir 2017; Faber 2007), weekly. SPY at min(1, 15% ÷ 21-day volatility), halved below its
  200-day average.
- **dip** (Connors & Alvarez 2009), daily. SPY and QQQ, half each: bought when RSI(2) < 10 above the 200-day average,
  sold on a close above the 5-day average.
- **Book:** trend 50%, equity 30%, dip 20%. A weight change under 2.5% of the book is not traded, except exits.

## Rules, fixed before the runs
Sharpe here = excess over T-bills (^IRX). Costs as the app charges them (`cost_of` on every unit traded).
1. **Sleeves** alone, three periods: crisis check 2007-06 → 2017-12 (NOT unseen: the old trend test used ETF data from
   2005, but never these rules), older 2017-12-29 → 3 years ago, recent 3 years. A sleeve is **kept** only if its
   excess Sharpe is above 0.3 in all three and its worst drop is smaller than SPY's. A dropped sleeve's share goes to
   the kept ones pro rata.
2. **Whole account**, kept sleeves only, in `account_lab` (as before: point-in-time members, same costs and window):
   - **V1:** the Core book replaces the multi-asset trend at its 30%; stock momentum bursts off.
   - **V2:** as V1 with the Core book at 50%.
   **Adopt** a variant only if its account Sharpe is higher than as configured in BOTH periods, at the configured AND
   at doubled costs, and its worst drop is at most 1 point deeper. Both pass → the higher recent Sharpe at doubled costs.
3. Trials: 73 → 78 (3 sleeves, 2 variants). If nothing passes, nothing is replaced, and that is reported.

## Rule 1 results
| Costs as set | Crisis check | Older | Recent | Kept |
|---|---|---|---|---|
| SPY | 0.44, −55% | 0.56, −34% | 0.82, −19% | |
| trend | 0.90, −13% | 0.37, −23% | 0.60, −13% | yes |
| equity | 0.58, −24% | 0.53, −15% | 0.72, −11% | yes |
| dip | 0.35, −14% | **0.14**, −10% | 0.45, −6% | **no** |

(Excess Sharpe, worst drop.) At doubled costs trend's older Sharpe is 0.27. Core book = trend 62.5% + equity 37.5%.

## Amendment before any whole-account result of V1/V2 was seen (stricter only)
G13 exposed a flaw in the whole-account test: about 88% of the signals are skipped for lack of cash and same-day
signals are taken in **alphabetical order**, so any small change reshuffles which trades get in. The same stock
momentum strategy scored +0.02R or +0.10R a trade depending on unrelated portfolio settings. One run is a lottery ticket.
From now on a variant is compared over **40 random same-day orders**, the same orders for every variant. To be
adopted it must pass rule 2 on the **median** Sharpe of the 40 orders (both periods, both cost levels, worst drop at
most 1 point deeper on the median) AND have the higher Sharpe in at least 60% of the paired orders in each of the four
cells. This also applies to G13's variant B, which passed its single-run rule.

## Round 1 results (median of 40 orders; `scripts/variant_lab.py`)
| | Older | Recent (range) | A year | Worst drop | Older, costs ×2 | Recent, costs ×2 | Verdict |
|---|---|---|---|---|---|---|---|
| As configured | 1.44 | **0.94** (0.31–1.71) | +18.1% | −21.1% | 1.33 | 0.79 | |
| B: band + hold buffer | 1.48 | 1.07 | +19.8% | −21.4% | 1.38 | 0.90 | **adopted** (70–78% paired wins) |
| V1: Core 30%, bursts off | 1.61 | 0.89 | +22.0% | −28.9% | 1.49 | 0.78 | rejected |
| V2: Core 50%, bursts off | 1.45 | 1.15 | +19.6% | −24.3% | 1.34 | 1.02 | rejected (older wins 55%, drop) |
| Bursts off alone (info) | 1.60 | 0.82 | +23.0% | −28.2% | 1.50 | 0.69 | |

**Correction:** the single run behind the earlier headline (recent Sharpe 1.10 vs SPY 1.09; G9, G11, G12) was a lucky
order. The typical account did not beat SPY in the last 3 years (0.94 vs 1.09). V1's deeper drop comes from
switching the stock bursts off, not from the Core book: crypto signals then take their cash.

## Round 2, the last one (fixed before any run)
The spread 0.31–1.71 says the signal part is a few big bets. Breadth: the same total risk over twice as many positions
of half the size. All against **B** (now the baseline), same amended rule, 40 orders:
- **S:** 8 positions × 0.25% risk per strategy (was 4 × 0.5%); total open risk unchanged at 2.5%.
- **S30:** S + the Core book instead of the multi-asset trend at 30% (stock bursts stay on).
- **S50:** S + the Core book at 50%.
Several pass → the highest median recent Sharpe at doubled costs. Trials 78 → 81. No further variants after this.

## Round 2 results (median of 40 orders, against B)
| | Older | Recent (range) | A year (recent) | Worst drop | Older ×2 | Recent ×2 | Paired wins | Verdict |
|---|---|---|---|---|---|---|---|---|
| S | 1.50 | 1.15 (0.21–1.41) | +18.2% | −20.8% | 1.42 | 0.97 | 47 / 55 / 60 / 55% | rejected |
| **S30** | 1.55 | 1.26 (0.74–1.67) | +17.6% (+14.3%) | −21.6% | 1.41 | 1.16 | 68 / 75 / 60 / 72% | **adopted** |
| S50 | 1.43 | 1.27 | | | | | older 30% | rejected |

## In the app
- The Core book replaces the multi-asset trend at 30% (`app/engine/corebook`: indicators → sleeves → book → simulate /
  live). The `dip` sleeve and the old trend code are deleted.
- 8 positions × 0.25% per signal strategy; no-trade band 20%; crypto hold buffer 2. The live decision, the live
  tracking and the Alpaca paper orders follow the same buffer and bands as the backtest.
- **Fix while wiring:** with the band, holdings that had grown could add up to more than 100% (a small loan) in
  `run_schedule`. Now scaled to 100%. The table below is after the fix; the verdict does not change.

## The app as configured now (`scripts/account_lab.py`, 81 trials)
| 2017-12-29 → 2026-12-03 | A year | Sharpe older | Sharpe recent | Return recent | Worst drop |
|---|---|---|---|---|---|
| Whole account, median of 40 orders | +17.4% | 1.54 (1.26–1.74) | 1.26 (0.74–1.70) | +14.3% | −21.5% |
| Costs ×2 | +15.4% | 1.39 | 1.15 | +12.6% | −22.6% |
| Costs ×3 | +14.0% | 1.28 | 0.97 (below SPY) | | |
| SPY | +13.8% | 0.66 | 1.09 | +17.5% | −33.7% |
| Core book alone | +8.5% | 0.73 | 1.14 | +11.6% | −17.0% |

- Recent Sharpe above SPY's in 37 of the 40 orders, but recent **return** above SPY's in only 5.
- Neighbours, for information only: Core book 20/40%, band 10/30%, buffer 1/3, 6 or 10 positions: all 8 still beat SPY
  by the rule at the usual costs; at doubled costs 7 of 8.
- Above T-bills the Core book alone has a lower Sharpe than SPY (0.46 / 0.71 vs 0.56 / 0.82). It earns its place inside
  the account, where its falls come at other times than the signals' losses.

## Limits
- All of it is the same history the choices were made on. The deflated Sharpe (0.98 after 82 trials) allows for the
  number of tries, not for a market that behaves differently from now on.
- The coin list of crypto momentum is today's, so its past is flattered. ETF prices for the crisis check were seen before.
- The test buys fractional shares. With whole shares (constant capital, 40 orders) the recent Sharpe is 1.27 / 1.25 /
  1.33 at $5,000 / $10,000 / $25,000 and the worst drop −20.5% to −21.3%: no real difference, other signals fill in.
- Same-day signal luck stays: one real account is one draw from the range above.

## Re-check of an older decision (fixed before the run)
Stock momentum was switched off on 2026-12-13 because of the whole-account test, which then used one alphabetical
order. The same question again with 40 orders, against the app as configured now:
- **M:** stock momentum on, at its 25%. Switched back on only if it passes the amended rule 2. If it fails, it stays
  off. This is a re-check, not a new idea; it still counts as a trial (81 → 82).

**Result: M rejected, stock momentum stays off.** Sharpe older / recent 1.19 / 1.06 against 1.54 / 1.26 without it
(costs ×2: 1.11 / 0.98 against 1.39 / 1.15), worst drop −24.2% against −21.5%, better in 0–17% of the paired orders.
Its recent return was higher (+17.0% against +14.3% a year), for more risk.

## The three risk profiles (information, fixed before the run)
Careful, Normal and Bold as the app sets them, 40 orders. Nothing is chosen from this: Normal stays the default
whatever the result, and it isn't counted as a trial. It is shown next to the buttons, drawdown included.

| | Sharpe older / recent | Costs ×2 | A year (recent) | Worst drop |
|---|---|---|---|---|
| Careful | 1.58 / 1.39 | 1.47 / 1.26 | +17.0% (+14.6%) | −19.3% |
| Normal | 1.54 / 1.26 | 1.40 / 1.15 | +17.4% (+14.3%) | −21.5% |
| Bold | 1.40 / 1.25 | 1.27 / 1.07 | +17.5% (+14.6%) | −22.4% |

Bold bought no extra return. Careful would have passed the adoption rule (70–78% paired wins), but the run was declared
information only, so the default did not change.
