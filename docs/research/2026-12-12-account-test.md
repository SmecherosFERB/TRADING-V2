# Whole-account test, survivorship and factor lab (U2, U3, U7)

Date: 2026-12-12 · Rules: [design](../superpowers/specs/2026-12-12-upgrade-program-design.md) (fixed before the runs).

## Data
- Historical S&P 500 members: github.com/hanshof/sp500_constituents (last change row 2025-08-23).
- 676 stocks were members at some time since 2016-11; 574 have free price data (Yahoo, Stooq). Of the 173 that
  left the index, only 80 have prices: takeovers and bankruptcies are often deleted at free sources.
- Member-weeks covered by price data: **88.7%**. The remaining survivorship is not removed, only reduced.
- Crypto: the 100-coin list is today's (no free point-in-time coin list) — crypto momentum keeps its survivorship.

## Run 1 — today's stock list (biased, for comparison)

**Beats SPY by the pre-registered rule: True** · Deflated Sharpe (60 trials): 0.96 · probabilistic Sharpe > 0: 1.00

| | Older | Recent | Whole test |
|---|---|---|---|
| Whole account (as configured) | +25.0% a year · Sharpe 1.50 · max DD -20.3% | +21.7% a year · Sharpe 1.15 · max DD -20.1% | +23.9% a year · Sharpe 1.37 · max DD -20.3% |
| SPY buy & hold | +11.5% a year · Sharpe 0.64 · max DD -33.7% | +18.4% a year · Sharpe 1.14 · max DD -18.8% | +13.8% a year · Sharpe 0.78 · max DD -33.7% |
| 60/40 SPY/IEF | +7.2% a year · Sharpe 0.65 · max DD -21.2% | +12.0% a year · Sharpe 1.20 · max DD -10.6% | +8.8% a year · Sharpe 0.81 · max DD -21.2% |
| Account without crypto momentum (information only) | +22.3% a year · Sharpe 1.44 · max DD -20.0% | +20.4% a year · Sharpe 1.21 · max DD -18.6% | +21.7% a year · Sharpe 1.35 · max DD -20.0% |
| Momentum stocks sleeve alone | +14.0% a year · Sharpe 0.62 · max DD -36.0% | +56.4% a year · Sharpe 1.15 · max DD -51.0% | +26.7% a year · Sharpe 0.84 · max DD -51.0% |
| Momentum crypto sleeve alone | +67.7% a year · Sharpe 1.33 · max DD -46.3% | +16.0% a year · Sharpe 0.54 · max DD -60.0% | +48.5% a year · Sharpe 1.06 · max DD -60.0% |
| Multi-asset trend sleeve alone | +11.8% a year · Sharpe 0.97 · max DD -16.4% | +6.8% a year · Sharpe 0.64 · max DD -12.5% | +10.1% a year · Sharpe 0.87 · max DD -16.4% |
| Fast crypto trend sleeve alone | +69.7% a year · Sharpe 1.25 · max DD -73.6% | +31.5% a year · Sharpe 0.95 · max DD -40.3% | +56.0% a year · Sharpe 1.15 · max DD -73.6% |

Signal trades taken, average R: high52 (crypto) +0.01R × 19, high52 (stocks) -0.04R × 69, momentum_burst (crypto) +0.03R × 193, momentum_burst (stocks) +0.07R × 131, pullback (stocks) +0.12R × 254

## Run 2 — point-in-time members (the official result)

# Whole-account test — point-in-time S&P 500 members
2017-12-29 → 2026-12-03 · recent period from 2023-12-12 · 21561 signal trades skipped for lack of free cash, 690 taken
**Beats SPY by the pre-registered rule: False** · Deflated Sharpe (60 trials): 0.68 · probabilistic Sharpe > 0: 1.00

| | Older | Recent | Whole test |
|---|---|---|---|
| Whole account (as configured) | +13.9% a year · Sharpe 0.95 · max DD -23.4% | +15.3% a year · Sharpe 0.94 · max DD -18.5% | +14.4% a year · Sharpe 0.95 · max DD -23.4% |
| SPY buy & hold | +11.5% a year · Sharpe 0.63 · max DD -33.7% | +18.4% a year · Sharpe 1.14 · max DD -18.8% | +13.8% a year · Sharpe 0.77 · max DD -33.7% |
| 60/40 SPY/IEF | +7.1% a year · Sharpe 0.64 · max DD -21.2% | +11.9% a year · Sharpe 1.19 · max DD -10.6% | +8.7% a year · Sharpe 0.80 · max DD -21.2% |
| Account without crypto momentum (information only) | +13.5% a year · Sharpe 1.04 · max DD -20.7% | +10.0% a year · Sharpe 0.75 · max DD -16.3% | +12.3% a year · Sharpe 0.94 · max DD -20.7% |
| Momentum stocks sleeve alone | -0.8% a year · Sharpe 0.07 · max DD -36.6% | +15.8% a year · Sharpe 0.57 · max DD -47.6% | +4.6% a year · Sharpe 0.30 · max DD -47.6% |
| Momentum crypto sleeve alone | +56.2% a year · Sharpe 1.20 · max DD -46.3% | +16.0% a year · Sharpe 0.54 · max DD -60.0% | +41.5% a year · Sharpe 0.97 · max DD -60.0% |
| Multi-asset trend sleeve alone | +11.7% a year · Sharpe 0.96 · max DD -16.4% | +6.8% a year · Sharpe 0.64 · max DD -12.5% | +10.0% a year · Sharpe 0.86 · max DD -16.4% |
| Fast crypto trend sleeve alone | +57.4% a year · Sharpe 1.13 · max DD -73.6% | +31.5% a year · Sharpe 0.95 · max DD -40.3% | +48.2% a year · Sharpe 1.06 · max DD -73.6% |

Signal trades taken, average R: high52 (crypto) +0.58R × 24, high52 (stocks) -0.06R × 78, momentum_burst (crypto) -0.05R × 187, momentum_burst (stocks) -0.18R × 140, pullback (stocks) +0.08R × 261

Monthly returns of the whole account:

| Year | Jan | Feb | Mar | Apr | May | Jun | Jul | Aug | Sep | Oct | Nov | Dec | Year |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 2017 |  |  |  |  |  |  |  |  |  |  |  | +0.0 | +0.0 |
| 2018 | +4.6 | -3.7 | -4.9 | +1.0 | +0.5 | +1.3 | +0.7 | -0.3 | -0.0 | -8.8 | -2.3 | -5.8 | -17.1 |
| 2019 | -1.4 | +3.0 | +3.3 | +2.5 | +14.4 | +7.6 | -4.8 | -4.1 | -2.3 | -0.8 | +0.0 | +2.9 | +20.5 |
| 2020 | +0.7 | +2.7 | -5.2 | +2.7 | +4.2 | +2.2 | +12.5 | +6.9 | -5.8 | -1.8 | +14.5 | +9.4 | +49.3 |
| 2021 | +12.1 | +8.2 | +6.2 | +4.4 | +0.9 | -0.9 | +1.4 | +7.5 | -5.3 | +7.4 | -2.5 | -1.8 | +42.8 |
| 2022 | -5.7 | +1.7 | +1.9 | -1.3 | -1.5 | -1.0 | -0.2 | -1.0 | -2.9 | +1.5 | -1.9 | -1.0 | -11.0 |
| 2023 | +3.4 | +4.3 | +5.8 | +1.0 | -2.7 | +2.9 | +0.6 | -3.5 | -2.1 | +0.8 | +2.7 | +3.2 | +17.4 |
| 2024 | -0.1 | +10.8 | +5.9 | -6.7 | +4.5 | -2.2 | -0.9 | -2.7 | +2.0 | -0.8 | +18.3 | -1.8 | +26.7 |
| 2025 | +2.7 | -6.9 | -5.1 | -1.6 | +3.4 | +2.5 | +7.0 | +0.1 | +1.7 | +2.8 | +2.7 | +1.3 | +10.1 |
| 2026 | +3.9 | +1.5 | +0.6 | +3.8 | +3.8 | +3.5 | -3.1 | +1.6 | +7.4 | -8.3 | -7.3 | +0.7 | +7.0 |

## U3 — the adoption rules re-run on point-in-time members

# Stock rules on point-in-time S&P 500 members

| Strategy | Older | Recent | Supported |
|---|---|---|---|
| pullback | +0.073R × 7711 | +0.056R × 4702 | ✅ |
| high52 | +0.001R × 1370 | +0.035R × 959 | ✅ |
| momentum_burst | +0.117R × 4705 | +0.038R × 2805 | ✅ |

Momentum portfolio (stocks): -0.8% / +11.7% a year vs the equal-weight member universe +9.6% / +13.5% (older / recent); max DD -47.6% vs -39.8% → ❌ not supported

## What it means
- **The whole account does not beat SPY by the pre-registered rule.** Over the whole test it earned about the same
  (+14.4% vs +13.8% a year) with a smaller worst drop (−23% vs −34%) and a higher Sharpe (0.95 vs 0.77), but in the
  last 3 years its Sharpe was lower (0.94 vs 1.14). Deflated Sharpe 0.68 with 60 trials: not convincing.
- **Survivorship was flattering the stock tests a lot:** on today's list the account showed +23.9% a year; with the
  stocks that really were members, +14.4%. Stock momentum fell from +26.7% to +4.6% a year.
- **The daily signal strategies keep a small positive edge** on member stocks (+0.04R to +0.12R per trade), so they
  stay "supported" by their rule; the 52-week high is close to zero in the older years.
- **Most of the account's extra return comes from the two crypto portfolios**, whose own history (2017–2021) was
  exceptional and, for crypto momentum, is still survivorship-biased.

## U7 — factor lab (does any number rank trades?)

# Factor lab — stocks (point-in-time S&P 500 members)
17646 trades · recent period from 2023-12-12 · rule: mean monthly IC > 0 with t ≥ 2 in both periods, and top quintile R > bottom quintile R in both

| Number | Older: IC (t) · top/bottom R | Recent: IC (t) · top/bottom R | Predicts |
|---|---|---|---|
| Setup quality | +0.080 (5.7) · +0.072 / +0.086R | +0.089 (5.6) · +0.013 / +0.025R | ❌ |
| Relative strength | +0.037 (2.2) · +0.014 / +0.070R | +0.033 (1.8) · -0.007 / +0.145R | ❌ |
| History (walk-forward) | -0.055 (-3.8) · -0.118 / +0.215R | -0.009 (-0.6) · -0.022 / +0.010R | ❌ |
| Liquidity | +0.014 (1.1) · +0.013 / -0.022R | +0.028 (1.6) · -0.155 / +0.222R | ❌ |
| Market (benchmark trend proxy) | -0.153 (-5.5) · -0.023 / +0.065R | -0.086 (-2.4) · -0.077 / +0.231R | ❌ |
| Total score | +0.022 (1.5) · -0.059 / +0.122R | +0.045 (2.4) · +0.000 / +0.117R | ❌ |
| stop distance | +0.244 (9.7) · +0.062 / +0.040R | +0.253 (8.1) · -0.017 / +0.082R | ❌ |

# Factor lab — crypto
2280 trades · recent period from 2023-12-12 · rule: mean monthly IC > 0 with t ≥ 2 in both periods, and top quintile R > bottom quintile R in both

| Number | Older: IC (t) · top/bottom R | Recent: IC (t) · top/bottom R | Predicts |
|---|---|---|---|
| Setup quality | +0.026 (0.6) · +0.270 / +0.851R | +0.008 (0.2) · +0.575 / +0.325R | ❌ |
| Relative strength | +0.083 (1.7) · +0.545 / +0.453R | -0.046 (-1.3) · +0.233 / +1.223R | ❌ |
| History (walk-forward) | -0.007 (-0.1) · +0.115 / +0.750R | +0.039 (1.1) · +0.211 / +0.911R | ❌ |
| Liquidity | -0.046 (-1.1) · +0.701 / +0.890R | +0.001 (0.0) · +0.010 / +0.773R | ❌ |
| Market (benchmark trend proxy) | -0.083 (-1.1) · +0.293 / +0.361R | -0.165 (-2.6) · +0.343 / +0.403R | ❌ |
| Total score | +0.006 (0.1) · +0.481 / +0.861R | -0.028 (-0.7) · +0.466 / +1.035R | ❌ |
| stop distance | +0.165 (3.1) · +0.622 / +0.843R | +0.204 (4.5) · +0.149 / +1.551R | ❌ |

**Result: nothing passes the pre-registered rule**, on stocks (point-in-time members) or crypto. Setup quality and
the stop distance have positive monthly rank correlations with R on stocks (t ≈ 5–10), but their top quintile did not
earn more than their bottom quintile, so the correlation doesn't turn into money; the market-trend part predicts
*backwards* on stocks (t −5.5 / −2.4). The score therefore stays what the 2026-12-04 score lab found: a filter, not a
ranking. Ranking BUYs by score (used to share the budget when several BUYs compete) has no measured benefit; a new
predictor must pass this lab before it may rank anything.
