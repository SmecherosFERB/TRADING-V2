# Crypto: why there are no signals, and a short-term strategy — design

Date: 2026-12-04 · Status: asked in conversation ("vezi de ce nu sunt deloc semnale pentru crypto … strategie short
term ca sunt mișcări mari"); the how was handed to Claude.

## Diagnosis (measured on the crypto research cache, 2026-12-03)
- BTC 52.8k vs its 200-day average 71.2k. The crypto regime has been "Risk-off" (score 11–19) since mid-November,
  so `entries = no`, and every long becomes **No buy** ("Market regime does not allow new entries"). Today hides
  No buy, so the page looks empty. The setups do fire: 73 momentum bursts and 315 pullbacks in the last 60 days.
- Shorts would be allowed in this regime, but they are disabled. Even switched on, they would be sized to 0: the
  position cap is the regime's "max exposure" (≈ 0% in Risk-off), and it was applied to shorts too.
- Every trade uses the market's exit rule (crypto: trail_ema20, up to 40 days); there is no short-term exit.

## Goals
1. **Per-setup exit rules** (`setups.<name>.exit: {mode, target_r, max_bars}`, optional, per market through
   `crypto_overrides`), used everywhere a trade is simulated, planned, tracked or alerted.
2. **New setup `oversold_bounce`** (long, counter-trend, short-term):
   - Signal: the 3-day return is ≤ −15%, RSI(3) ≤ 15, and the 20-day average dollar volume is ≥ $10M.
   - Entry: the next open.
   - Stop: below the signal day's low, kept between 1.5 and 3 ATR (as every setup).
   - Exit: `fixed`, with a 1.5R target and at most 5 bars.
   - Counter-trend: the regime does not block it. It is sized at the reduced risk with an exposure cap of at least
     25%.
3. **Crypto shorts with a short-term exit** (`breakdown`, `failed_rally`): `fixed`, with a 2R target and at most 10
   bars. Shorts get a mirrored exposure cap (high when the market is weak).
4. Lab script `backend/scripts/crypto_short_term_lab.py`. Results go in
   `docs/research/2026-12-04-crypto-short-term.md`.

## Rules fixed before any result is seen
Costs: 0.2% per trade (crypto); shorts also pay 0.03% per day of funding. Split: older years vs the last 3. The bear
sample is days when BTC is below its 200-day average.
- **oversold_bounce** is enabled for crypto only if all of these hold:
  - expectancy > 0 in **both** periods;
  - ≥ 100 cases overall and ≥ 30 recent;
  - expectancy > 0 in the bear sample, with ≥ 30 cases there.
- **Each crypto short** (with the short-term exit) is enabled only if, in the bear sample, all of these hold:
  - expectancy > 0 in both periods;
  - ≥ 100 cases overall and ≥ 30 recent.
- Anything that fails stays off (still selectable in Admin), and the report says so. No parameter is tuned after
  seeing results.
- Stocks are unchanged: `oversold_bounce` stays disabled for stocks (not tested there).

## Non-goals
Intraday data, leverage, futures-specific orders, changing the stock rules.

## Addendum (written after the short-term results, before this test was run)
The short-term candidates all failed. A separate question decides whether crypto can show any BUY in a Risk-off
market: **does the regime block help on crypto?**
- **Proxy for "entries = no":** BTC trend score below 40 (the 4-point trend, as in the score lab), because the full
  regime has no history.
- **Rule:** crypto longs are allowed during "no entries", at the reduced risk, only if all of these hold:
  - the enabled long setups pooled, with the crypto exit (trail_ema20), on proxy-blocked days, have expectancy > 0
    in **both** periods;
  - ≥ 100 cases and ≥ 30 recent.
- Otherwise the block stays, and the app explains it on Today instead of looking empty.
