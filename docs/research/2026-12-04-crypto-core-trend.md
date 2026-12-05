# Crypto core trend (BTC/ETH trend with cash)

Date: 2026-12-04 · Tool: `backend/scripts/core_trend_lab.py` · Data: BTC and ETH daily closes (Binance mirror) ·
Rule fixed before the run: [design](../superpowers/specs/2026-12-04-crypto-core-trend-design.md).

**How it works:**
- **Trend:** each coin gets 3 trend votes (is it up over 20, 60 and 125 days?).
- **Size:** weight = ½ × the share of up-votes × min(1, 50% ÷ its yearly volatility). The rest of the budget stays
  in cash.
- **Trading:** trades at the next close, only when a weight moves by 10% or more of the budget. Cost: 0.2% of each
  trade.

**Decision: adopted.** In both the older years and the last 3 years it had a higher Sharpe ratio, a smaller worst
drawdown and a positive yearly return.

Adopted: **True** · trades: trend 719, buy-and-hold 108

| Period | Strategy | CAGR | Sharpe | Max drawdown |
|---|---|---:|---:|---:|
| older | Core trend | +39.2% | 1.18 | -43.4% |
| older | Buy & hold 50/50 | +27.2% | 0.71 | -87.3% |
| recent | Core trend | +11.0% | 0.51 | -31.3% |
| recent | Buy & hold 50/50 | +0.2% | 0.27 | -61.5% |
| all | Core trend | +29.1% | 0.98 | -43.4% |
| all | Buy & hold 50/50 | +17.4% | 0.59 | -87.3% |

## Year by year

| Year | Core trend | Buy & hold 50/50 |
|---|---:|---:|
| 2017 | -4% | +0% |
| 2018 | -15% | -75% |
| 2019 | +65% | +43% |
| 2020 | +184% | +400% |
| 2021 | +82% | +208% |
| 2022 | -30% | -65% |
| 2023 | +49% | +122% |
| 2024 | +42% | +81% |
| 2025 | +5% | -5% |
| 2026 | -9% | -42% |

## Reading it honestly
- **It wins by losing less.** In the crashes (2018, 2022, the 2026 slide) it was mostly in cash. In strong years
  it often earned less than holding, because it buys back after the trend turns up.
- **It is not a hedge fund.** Two coins and one rule, so expect long flat periods and whipsaws (≈ 80 trades a year).
- **Survivorship is not a problem here** (BTC and ETH have existed throughout), but nine years is still a small
  sample.
- **Today (2026-12-03):** all six trend votes are down, so the core is 100% cash.

## Robustness check (2026-12-05, vectorbt) — verdict: fragile

Rule fixed before the run (design doc): robust only if ≥ 75% of 36 neighbouring settings beat buy-and-hold on Sharpe
and drawdown in both periods, **and** the trend's Sharpe beats buy-and-hold's in ≥ 90% of 1,000 block-bootstrap
samples.
- **Neighbouring settings:** 28 of 36 pass (78%). The result doesn't hinge on one lucky setting. The only failures
  are mostly the widest trade band (0.20), which trades too late.
- **Luck check:** 69.9% of the bootstrap samples beat buy-and-hold on Sharpe. That's not enough to call the
  Sharpe edge statistically certain.
- **What is solid:** every setting cut the worst drop, to between −27% and −55%, against −87% for holding. From
  Aug 2017, holding had the higher yearly return: +31% against about +25% for the adopted setting (this window
  starts before the 2017 peak, unlike the main test).
- **What changes:** the rule stays as adopted; the card now says "fragile" and that the sure benefit is smaller
  drops. (The vectorbt run also cross-checks our own backtester: same direction, similar numbers.)

Combinations passing (both periods, Sharpe and drawdown vs buy-and-hold): **28 / 36** (78%, needs ≥ 75%)
Bootstrap share (trend Sharpe > buy-and-hold, 1,000 samples): **69.9%** (needs ≥ 90%)
Verdict: **fragile**

| Horizons | Vol target | Band | Passes | CAGR | Sharpe | Max drawdown |
|---|---:|---:|---|---:|---:|---:|
| (10, 40, 90) | 35% | 0.05 | yes | +21.4% | 0.96 | -35.4% |
| (10, 40, 90) | 35% | 0.10 | yes | +20.5% | 0.90 | -36.6% |
| (10, 40, 90) | 35% | 0.20 | no | +19.3% | 0.75 | -48.2% |
| (10, 40, 90) | 50% | 0.05 | yes | +29.4% | 0.99 | -46.7% |
| (10, 40, 90) | 50% | 0.10 | yes | +27.9% | 0.95 | -43.4% |
| (10, 40, 90) | 50% | 0.20 | yes | +32.8% | 1.01 | -46.0% |
| (10, 40, 90) | 65% | 0.05 | yes | +33.2% | 0.97 | -54.5% |
| (10, 40, 90) | 65% | 0.10 | yes | +31.1% | 0.93 | -53.7% |
| (10, 40, 90) | 65% | 0.20 | yes | +32.6% | 0.94 | -45.7% |
| (20, 60, 125) | 35% | 0.05 | yes | +20.9% | 0.94 | -33.9% |
| (20, 60, 125) | 35% | 0.10 | yes | +21.9% | 0.94 | -33.4% |
| (20, 60, 125) | 35% | 0.20 | no | +20.3% | 0.77 | -49.1% |
| (20, 60, 125) | 50% | 0.05 | yes | +27.3% | 0.94 | -45.4% |
| (20, 60, 125) (adopted) | 50% | 0.10 | yes | +25.5% | 0.88 | -45.1% |
| (20, 60, 125) | 50% | 0.20 | no | +25.4% | 0.82 | -47.3% |
| (20, 60, 125) | 65% | 0.05 | yes | +30.2% | 0.91 | -52.6% |
| (20, 60, 125) | 65% | 0.10 | yes | +29.6% | 0.89 | -52.6% |
| (20, 60, 125) | 65% | 0.20 | yes | +29.4% | 0.87 | -46.6% |
| (30, 90, 180) | 35% | 0.05 | yes | +19.8% | 0.91 | -26.9% |
| (30, 90, 180) | 35% | 0.10 | yes | +20.2% | 0.88 | -35.1% |
| (30, 90, 180) | 35% | 0.20 | no | +18.0% | 0.76 | -36.4% |
| (30, 90, 180) | 50% | 0.05 | yes | +25.7% | 0.90 | -36.2% |
| (30, 90, 180) | 50% | 0.10 | yes | +27.2% | 0.92 | -36.7% |
| (30, 90, 180) | 50% | 0.20 | no | +22.0% | 0.77 | -52.4% |
| (30, 90, 180) | 65% | 0.05 | yes | +29.4% | 0.90 | -43.6% |
| (30, 90, 180) | 65% | 0.10 | yes | +27.9% | 0.86 | -44.4% |
| (30, 90, 180) | 65% | 0.20 | no | +24.4% | 0.78 | -51.9% |
| (20, 60, 250) | 35% | 0.05 | yes | +19.6% | 0.91 | -29.7% |
| (20, 60, 250) | 35% | 0.10 | yes | +20.9% | 0.92 | -31.8% |
| (20, 60, 250) | 35% | 0.20 | no | +20.9% | 0.78 | -43.8% |
| (20, 60, 250) | 50% | 0.05 | yes | +25.5% | 0.91 | -39.6% |
| (20, 60, 250) | 50% | 0.10 | yes | +25.7% | 0.90 | -39.3% |
| (20, 60, 250) | 50% | 0.20 | no | +23.9% | 0.81 | -51.7% |
| (20, 60, 250) | 65% | 0.05 | yes | +27.5% | 0.87 | -47.0% |
| (20, 60, 250) | 65% | 0.10 | yes | +27.7% | 0.87 | -47.0% |
| (20, 60, 250) | 65% | 0.20 | yes | +25.3% | 0.80 | -51.6% |
| buy & hold 50/50 | | | | +31.0% | 0.74 | -87.3% |
