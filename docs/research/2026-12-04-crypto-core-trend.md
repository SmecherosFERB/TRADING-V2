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
