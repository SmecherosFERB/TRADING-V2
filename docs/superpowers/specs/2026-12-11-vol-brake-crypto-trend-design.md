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

## Results of the pre-registered checks (added after the run; rules above unchanged)
`scripts/portfolios_lab.py`, run 2026-12-11; recent period from 2023-12-11; costs 0.001 stocks / 0.002 crypto.

| Check | Older | Recent | Whole test | Rule |
|---|---|---|---|---|
| **Brake, momentum stocks** (target 16%) | CAGR +5.7%, Sharpe 0.46, max DD −26.2% | CAGR +24.7%, Sharpe 1.37, max DD −15.3% | max DD −26.2% | ❌ |
| Momentum stocks without brake | CAGR +13.8%, Sharpe 0.61 | CAGR +57.1%, Sharpe 1.16 | max DD −51.0% | benchmark |
| **Brake, momentum crypto** (target 60%) | CAGR +73.5%, Sharpe 1.43, max DD −48.4% | CAGR +16.0%, Sharpe 0.54, max DD −60.0% | max DD −60.0% | ✅ |
| Momentum crypto without brake | CAGR +120.7%, Sharpe 1.42 | CAGR +9.0%, Sharpe 0.49 | max DD −76.8% | benchmark |
| **Fast crypto trend, 28 days** | CAGR +80.3%, Sharpe 1.35, max DD −74.5% | CAGR +31.3%, Sharpe 0.95, max DD −40.6% | max DD −74.5% | ✅ |
| Equal-weight buy & hold BTC + ETH | CAGR +45.6%, Sharpe 0.88 | CAGR +0.4%, Sharpe 0.28 | max DD −87.8% | benchmark |
| 14-day trend (information only) | Sharpe 1.18 | CAGR −9.0%, Sharpe −0.10 | max DD −65.1% | — |
| 56-day trend (information only) | Sharpe 1.20 | CAGR +18.3%, Sharpe 0.65 | max DD −65.2% | — |

- **Brake on stock momentum: not supported.** It halved the worst drawdown (−51% → −26%) and had the higher Sharpe
  recently, but its older-period Sharpe was lower (0.46 vs 0.61): at an average 49% exposure it gave up too much
  return. Available in the settings, off by default.
- **Brake on crypto momentum: supported**, on by default. The worst drawdown fell from −77% to −60% and the recent
  Sharpe rose; in the older period the Sharpe was only a hair higher (1.43 vs 1.42), so the gain is mostly the smaller
  falls, at the cost of a lower CAGR in the strong older years (average exposure 64%).
- **Fast crypto trend: supported**, on by default. Higher Sharpe in both periods and a smaller worst drawdown — but
  that drawdown is still −74.5%: size it small. The result depends on the lookback: 56 days also beat buy-and-hold,
  14 days lost money in the recent period.
