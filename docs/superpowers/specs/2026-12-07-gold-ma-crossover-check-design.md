# Gold MA 20/60 crossover check (pre-registered)

Written and committed **before** running the test. Nothing below changes after seeing results.

## Why
The user wants a Crypto Pro gold preset based on a social-media clip ("Trade by Data", citing a 2010 Central Bank
of Bolivia working paper). The clip claims +$34,401 with 0.1 lot from 1 Jan 2025 to 30 Nov 2026, including
spread, swap and commission. We check it on data we can get before presenting it as anything more than "the
clip's rules".

## Strategy (exactly as in the clip)
- XAU/USD, 15-minute candles, simple moving averages of the close: SMA 20 and SMA 60.
- At every candle close: SMA20 > SMA60 → be long; SMA20 < SMA60 → be short. Always one position, always in the
  market. When the side switches, close and open the opposite.
- No stop loss, no take profit. Held overnight and over weekends.
- Size 0.1 lot = 10 oz.
- Fill: at the **next candle's open** after the close that switched (a signal on a closed candle can't be filled at
  that same close).

## Costs (per 0.1 lot)
- Spread + commission: $0.32 per oz per round trip → **$3.20 per trade**.
- Swap per night held (17:00 New York rollover): long −$5.00, short −$1.00.

## Data
- Primary (available now): Yahoo `GC=F` 15-minute candles, last ~60 days. COMEX front-month futures, not spot.
  A constant futures-spot gap does not change SMA crossovers, but contract rolls can cause a jump: a known
  limitation, reported with the result.
- If Dukascopy XAU/USD spot minute data for Jan 2025 – Nov 2026 becomes downloadable, the same rules are run on it
  as well and reported separately.

## Verdict rule
"Holds up on this data" only if **all** of:
1. Net P&L after costs > 0 over the whole window.
2. Net P&L > 0 in **each half** of the window (first half / second half by time).
3. Maximum drawdown (on closed + open P&L) is smaller than the net profit.

Otherwise: "does not hold up on this data". Buy-and-hold of 0.1 lot over the same window is reported for
context only; it is not part of the rule.

## What the verdict changes
- Holds up → the gold preset is offered as "Gold MA 20/60 (clip rules, checked on N days)".
- Does not hold up → the preset is still offered (the user asked for it), labelled "not supported by our check"
  with the numbers, and paper trading only.

## Result (added after the run; rules above unchanged)
Data: Yahoo `GC=F` 15m, 2026-09-28 → 2026-12-07 (70 days, 4,495 candles). Dukascopy spot history refused the
download (HTTP 429), so the long window could not be checked.

| | |
|---|---|
| Trades | 85 (~8.5 / week, average hold 19.7 h, 38% winners) |
| Net P&L, 0.1 lot | **+$5,032** (costs $272, swap −$133) |
| First half / second half | **−$1,956** / +$7,121 |
| Max drawdown | −$3,348 |
| Buy & hold 0.1 lot | −$4,486 (gold 4,232 → 3,784) |

**Verdict: does not hold up on this data.** Rule 2 fails (the first half lost money). Rules 1 and 3 pass. It
behaves like a classic trend follower: many small losses while gold chops sideways, a few large wins in trends.
70 days is far too short to confirm or reject the clip's 23-month claim. The preset is offered labelled "not
supported by our check", paper only, per the rule above.
