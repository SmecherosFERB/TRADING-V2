# Strategy improvements for real-world profit — design and pre-registered rules

Date: 2026-12-13. Written and committed **before** any test of these changes; the rules below are not changed after.

## Why only these changes
The whole-account test (2026-12-12) showed: the app does not beat SPY by our rule; stock momentum is a drag on
point-in-time data (+4.6% a year, −0.8% in the older years, worst drop −48%); the signal strategies have small edges
(+0.04R to +0.12R a trade) and most of their signals are skipped for lack of cash; no number ranks trades. About 60
variants have been tried on this history already, so every extra variant makes a lucky backtest more likely. This
round therefore tests **only two decisions**, each with strong reasons fixed in advance, and nothing is fine-tuned.

## D1. Every signal strategy must survive double costs
Real fills are worse than backtests (slippage, spreads, fees). Small edges are the first to vanish.
- For each signal strategy × market that is on by default (pullback stocks; 52-week high stocks and crypto; momentum
  burst stocks and crypto): recompute its expectancy with the round-trip cost **doubled** (stocks 0.002, crypto
  0.004). Stocks on point-in-time S&P 500 members; crypto on the research cache.
- **Rule:** it stays on by default only if its expectancy is **> 0 in both periods** (older, last 3 years) at double
  costs. Otherwise it is switched off by default for that market, labelled "Off: its edge did not survive double
  costs", and stays available in its settings.

## D2. Capital allocation of the whole account
Stock momentum takes 25% of capital and loses on fair data, while the signal strategies are starved of cash.
Variants of the whole-account test (scripts/account_lab.py, point-in-time members, everything else as configured
after D1):
- **A** — today's allocation (the benchmark of this decision).
- **B** — stock momentum off; its 25% stays as cash for the signal strategies.
- **C** — stock momentum off; its 25% is held in SPY (a "core" index holding, rebalanced with the other portfolios).

**Rule:** a variant replaces A only if its Sharpe is higher than A's in **both** periods **and** its whole-test
maximum drawdown is no more than 2 percentage points worse. If B and C both pass, the one with the higher whole-test
Sharpe is adopted. The adopted allocation becomes the default; the others stay possible through the settings.

## Bookkeeping
- Trials for the Deflated Sharpe go from 60 to **70** (this round adds 5 D1 checks and 2 D2 variants, rounded up).
- After the decisions, the whole-account test is re-run as configured and the Stats page card is updated, whatever the
  verdict.
- Nothing else changes in this round: no new indicators, thresholds, lookbacks or exits.

## Results (added after the runs; rules above unchanged)
`scripts/cost_lab.py` and `scripts/account_lab.py`, 2026-12-13; stocks on point-in-time S&P 500 members; whole-account
window fixed at 2017-12-29 → 2026-12-03; recent period from 2023-12-12.

**D1 — double costs:**

| Strategy | Market | Older (2× costs) | Recent (2× costs) | Stays on |
|---|---|---|---|---|
| Pullback | stocks | +0.048R × 7,711 | +0.032R × 4,702 | ✅ |
| 52-week high | stocks | −0.016R × 1,370 | +0.018R × 959 | ❌ → off by default |
| Momentum burst | stocks | +0.096R × 4,705 | +0.017R × 2,805 | ✅ |
| 52-week high | crypto | +0.736R × 94 | +0.339R × 99 | ✅ |
| Momentum burst | crypto | +0.537R × 1,269 | +0.317R × 1,825 | ✅ |

**D2 — capital allocation (after D1):**

| Variant | Sharpe older | Sharpe recent | Max DD | Whole test | Passes |
|---|---|---|---|---|---|
| A as configured | 1.07 | 1.12 | −21.3% | +17.2% a year, Sharpe 1.09 | benchmark |
| **B** stock momentum off, 25% as cash | 1.58 | 1.16 | −21.9% | +21.6% a year, Sharpe 1.44 | ✅ adopted |
| C stock momentum off, 25% in SPY | 1.33 | 1.25 | −22.8% | +19.6% a year, Sharpe 1.31 | ✅ (lower Sharpe than B) |

**Whole account as configured now:** +21.6% a year, Sharpe 1.44, max drawdown −21.9%, vs SPY +13.8%, 0.77, −33.7%.
It **beats SPY by the 2026-12-12 rule**, but only just in the last 3 years (Sharpe 1.16 vs 1.14; return +16.4% vs
+18.4%). Deflated Sharpe 0.99 with 70 trials. Without crypto momentum (whose coin list is still today's) the account
would have made +17.2% a year, Sharpe 1.36. Caveats: these two decisions were made on the same history they are
judged on; signal trades are booked at exit; free data covers 89% of S&P 500 member-weeks. Paper trading comes before
real money.
