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
