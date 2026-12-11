# Volatility brake on momentum, and a faster crypto trend — design and pre-registered checks

Date: 2026-12-11. Written and committed **before** any code or test run; the rules below are not changed after.

## 1. Volatility brake on the momentum portfolio
Source: Barroso & Santa-Clara, "Momentum Has Its Moments" (JFE 2015): scaling momentum to a constant volatility
nearly removed its crashes and nearly doubled its Sharpe ratio (1927–2011); later work confirms the drawdown cut and
finds the benefit is specific to momentum.

**Rule (each market separately: stocks, crypto):**
- At each rebalance, after the usual picks: take the daily returns of the equal-weight basket of the picks over the
  last `vol_lookback_days` rows (126 ≈ 6 months) and annualise their standard deviation (× √252 stocks, × √365
  crypto).
- Exposure = min(1, target ÷ that volatility). The picks get exposure ÷ N each; the rest stays cash. Never above 100%
  (no borrowing).
- Targets: **stocks 16% a year, crypto 60% a year** — about the long-run volatility of SPY and of BTC, so the brake
  only acts when the basket is wilder than the market usually is. 0 switches the brake off.
- Everything else (picks, market filter, rebalance, costs) unchanged.

**Pre-registered check (each market):** braked vs unbraked momentum portfolio, same data, settings and costs.
"Supported" if **both**:
1. the maximum drawdown over the whole test is smaller with the brake, **and**
2. the Sharpe ratio is higher with the brake in **both** periods (older, and the last 3 years).

Supported → the brake is on by default for that market. Not supported → it stays available in the strategy's
settings, off by default, labelled "not supported by our check" with its numbers.

## 2. Faster crypto trend (BTC, ETH)
Source: Liu & Tsyvinski, "Risks and Returns of Cryptocurrency" (RFS 2021): significant time-series momentum at daily
and weekly horizons for Bitcoin, Ethereum and Ripple.

**Rule:**
- A separate portfolio: **10% of capital**, split equally over BTC and ETH (each can be switched off).
- At each weekly check (the last day of each ISO week in the data), an asset is held while its return over the last
  **28 days** is positive; otherwise its share is cash.
- A decision at a close is traded at the next close; crypto cost 0.002 per traded value (as in the app).
- Its own budget: the multi-asset trend may hold BTC/ETH too (200-day rule); the two never share money.

**Pre-registered check:** against equal-weight buy-and-hold of BTC and ETH (rebalanced weekly, same costs).
"Supported" if its Sharpe ratio is higher in **both** periods **and** its maximum drawdown over the whole test is
smaller (trend following promises risk reduction, not higher return — the same rule as the multi-asset trend).

Not part of the rule, shown for information only: the same test with 14- and 56-day lookbacks.

Supported or not, the strategy is added (the user asked for it); its card shows the result. Default: on if
supported, off if not.

## Data, periods, costs
- Research caches as in 2026-12-10: 322 stocks (2016-11 → 2026-12), 100 coins incl. BTC/ETH (2017-08 → 2026-12).
- Recent period: the last `validation.recent_years` (3) years; older: everything before.
- Costs as in the app: 0.001 stocks, 0.002 crypto per traded value.
- Survivorship: the caches hold today's members; the brake test compares the strategy with itself, so survivorship
  affects both sides equally.

## In the app
- Momentum card: when the brake acts, "Volatility brake: holding X% (basket volatility Y% a year)"; amounts shrink
  accordingly.
- New "Fast crypto trend" card on Today with each asset's 28-day return, held or cash, next check, and its live record
  (same forward tracking as the other portfolios: decisions saved once, never rewritten).
- Admin → Strategies: its own card and settings drawer (on/off, capital share, lookback, assets, brake for momentum).
