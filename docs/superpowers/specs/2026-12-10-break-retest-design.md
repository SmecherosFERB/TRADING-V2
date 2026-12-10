# Break & retest setups (pre-registered)

Written and committed **before** the setups are run on history. The rules, parameters and the adoption rule below do
not change after results are seen. The user asked for a break-and-retest strategy for TRADING-V2.

## The setups

### Long: `break_retest` ("Break & retest")
Daily bars; every condition at bar i uses only bars ≤ i.
1. **Level.** For a breakout bar k: L = the highest high of the 50 bars before k.
2. **Break (bar k).** All of:
   - close ≥ L × 1.01;
   - volume ≥ 1.3 × its 50-day average;
   - close in the upper half of the day's range;
   - close > SMA200.
3. **Retest (bar i, 2 to 15 bars after the most recent break).** All of:
   - **Moved away:** the highest high between k+1 and i−1 is ≥ L × 1.03.
   - **Touch:** low ≤ L × 1.01.
   - **Hold:** close ≥ L and low ≥ L × 0.97.
   - **No failure in between:** no close below L × 0.98 from k+1 to i−1.
   - **First retest only:** no bar from k+1 to i−1 touched (low ≤ L × 1.01).
   - **Trend and candle:** close > SMA200, and close in the upper half of the day's range.
4. **Entry:** buy stop just above the retest bar's high (`plan.trigger_buffer`).
5. **Stop:** the plan's rule beyond the lowest low of the last 3 bars, with the usual ATR limits. Targets, exits,
   sizing, costs and scoring are the same as every other setup.
6. **Quality (0–1):**
   - 0.4 × breakout volume ratio / 3;
   - plus 0.3 × the retest bar's close position in its range;
   - plus 0.3 × closeness of the retest low to L (1 at the level, 0 at 3% away).

### Short: `break_retest_short` ("Break & retest (short)")
The exact mirror of the long setup:
- the level is the lowest low of the 50 bars before the break;
- break close ≤ L × 0.99, volume ≥ 1.3×, close in the lower half, close < SMA200;
- moved away: the lowest low after the break ≤ L × 0.97;
- touch: high ≥ L × 0.99;
- hold: close ≤ L and high ≤ L × 1.03;
- no close above L × 1.02 in between; first retest only;
- close < SMA200, close in the lower half.

Entry: sell stop below the retest bar's low. Stop beyond the highest high of the last 3 bars. Shorts keep the app's
half risk (`plan.short_risk_mult`).

## How it is measured
- The strategy lab's simulator, the same one the live odds use: costs, gaps, same-bar stop-first, and each market's
  current exit mode.
- **Stocks:** the 322-stock research cache (daily, 2016-11 → 2026-12), benchmark SPY.
- **Crypto:** the 100-coin research cache, benchmark BTC.
- **Periods:** older years vs the last 3 years (`validation.recent_years`).
- **Context only, not part of the rule:**
  - the existing long setups pooled, and `high52` (buying the break itself);
  - a sensitivity check (level lookback 20 and 100 bars; retest window up to 10 and 20 bars), reported to show
    whether the result depends on the exact numbers. It never changes the shipped parameters.

## Adoption rule (per market)
This is the rule from the 2026-12-04 strategy-lab design for new setups.
- **Long:** enabled by default only if expectancy > 0 in **both** periods **and** there are ≥ 100 cases in the recent
  period.
- **Short:** measured on bear days (benchmark below its SMA200), where the app would act on it. Enabled by default
  only if expectancy > 0 in both periods of that sample, with ≥ 100 cases overall and ≥ 30 in the recent period.
- **Crypto:** a market that passes when the other doesn't gets its own default (`crypto_overrides`).
- **Otherwise** the setup ships **disabled**. It can still be switched on in Admin → Advanced settings, and the
  result is written down here.
