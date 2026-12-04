# Crypto: why there are no signals, and short-term strategies

Date: 2026-12-04 · Tool: `backend/scripts/crypto_short_term_lab.py`. Data: today's top 100 coins, daily bars Aug 2017
→ Dec 2026 (Binance mirror), benchmark BTC. Costs: 0.2% per trade, plus 0.03% funding per day for shorts. Rules
fixed before each run: [design](../superpowers/specs/2026-12-04-crypto-short-term-design.md).

## Why there are no crypto signals
- **The market is in a crash.** BTC is at 52.8k against a 200-day average of 71.2k, and the crypto regime has
  scored 11–19 ("Risk-off") since mid-November.
- **The regime blocks new longs.** In Risk-off every long setup becomes **No buy**, and Today hides No buy.
- **The setups still fire:** 73 momentum bursts and 315 pullbacks in the last 60 days, all blocked.
- **Now explained on Today.** The page shows "Crypto longs paused" with the number of blocked setups and a button
  to see them.

## Decisions
- **Keep the Risk-off block for crypto.**
  - Longs on blocked days earned −0.01R per trade in the last 3 years (611 trades), against +0.26R per trade at
    other times (2,715 trades).
  - In the older years blocked days still made +0.28R, but the rule needs both periods, so the block stays.
- **Short-term oversold bounce:** not enabled. A 3-day drop of 15% or more with RSI(3) ≤ 15; buy the next open;
  1.5R target; out after 5 days.
  - Overall it lost: −0.04R (older) and −0.07R (recent) per trade.
  - In bear markets: −0.14R (older) and +0.06R (recent).
- **Crypto shorts with a short-term exit:** not enabled. Exit at a 2R target or after 10 days.
  - Breakdown: −0.11R per trade in bear markets.
  - Failed rally: −0.06R per trade in bear markets.
  - Even in this crash, shorting didn't pay after costs and funding.
- **Fixed: short positions are no longer sized to 0 in a weak market.** Shorts now use a mirrored exposure cap.
  This only matters if you switch shorts on.

## Full results
## oversold_bounce — exit fixed, target 1.5R, max 5 bars → **stay off**

| Sample | Period | Result |
|---|---|---|
| All days | older | 726 cases · win 50% · -0.036R (-0.09…+0.01) · total -25.9R |
| All days | recent | 816 cases · win 52% · -0.069R (-0.12…-0.02) · total -55.9R |
| All days | all | 1542 cases · win 51% · -0.053R (-0.09…-0.02) · total -81.8R |
| Bear (BTC < 200-day avg) | older | 454 cases · win 47% · -0.136R (-0.20…-0.07) · total -61.7R |
| Bear (BTC < 200-day avg) | recent | 329 cases · win 58% · +0.056R (-0.02…+0.13) · total +18.5R |
| Bear (BTC < 200-day avg) | all | 783 cases · win 52% · -0.055R (-0.10…-0.01) · total -43.2R |

## breakdown — exit trail_ema20, target 2.0R, max 20 bars → **stay off**

| Sample | Period | Result |
|---|---|---|
| All days | older | 73 cases · win 48% · +0.068R (-0.09…+0.22) · total +4.9R |
| All days | recent | 71 cases · win 21% · -0.243R (-0.38…-0.11) · total -17.2R |
| All days | all | 144 cases · win 35% · -0.085R (-0.19…+0.02) · total -12.3R |
| Bear (BTC < 200-day avg) | older | 68 cases · win 50% · +0.065R (-0.09…+0.22) · total +4.4R |
| Bear (BTC < 200-day avg) | recent | 67 cases · win 18% · -0.280R (-0.42…-0.14) · total -18.8R |
| Bear (BTC < 200-day avg) | all | 135 cases · win 34% · -0.106R (-0.21…+0.00) · total -14.4R |

## failed_rally — exit trail_ema20, target 2.0R, max 20 bars → **stay off**

| Sample | Period | Result |
|---|---|---|
| All days | older | 1451 cases · win 31% · -0.018R (-0.07…+0.03) · total -25.7R |
| All days | recent | 2066 cases · win 32% · -0.008R (-0.05…+0.03) · total -17.1R |
| All days | all | 3517 cases · win 31% · -0.012R (-0.04…+0.02) · total -42.8R |
| Bear (BTC < 200-day avg) | older | 1070 cases · win 31% · -0.024R (-0.08…+0.03) · total -25.6R |
| Bear (BTC < 200-day avg) | recent | 1346 cases · win 32% · -0.025R (-0.07…+0.03) · total -33.9R |
| Bear (BTC < 200-day avg) | all | 2416 cases · win 31% · -0.025R (-0.06…+0.01) · total -59.5R |


## Does the Risk-off block help? (long setups, crypto exit) → **keep the block**

| Days | Period | Result |
|---|---|---|
| Blocked (BTC trend < 40) | older | 521 cases · win 29% · +0.284R (+0.06…+0.50) · total +147.7R |
| Blocked (BTC trend < 40) | recent | 611 cases · win 23% · -0.012R (-0.16…+0.14) · total -7.2R |
| Blocked (BTC trend < 40) | all | 1132 cases · win 26% · +0.124R (-0.01…+0.25) · total +140.5R |
| Allowed | older | 1798 cases · win 29% · +0.535R (+0.35…+0.72) · total +961.2R |
| Allowed | recent | 2715 cases · win 27% · +0.261R (+0.15…+0.38) · total +708.4R |
| Allowed | all | 4513 cases · win 27% · +0.370R (+0.27…+0.47) · total +1669.7R |

