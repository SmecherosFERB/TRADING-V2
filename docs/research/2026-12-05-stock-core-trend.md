# Stock core trend (SPY / QQQ with T-bills)

Date: 2026-12-05 · Tool: `backend/scripts/core_trend_lab.py --market stocks` · Data: Yahoo daily, SPY, QQQ and BIL
(T-bills), test from 2008-05-29 (when all three have a year of history) · Rule fixed before the run:
[design](../superpowers/specs/2026-12-05-stock-core-trend-design.md).

**How it works:**
- **Trend:** each ETF gets 3 votes — did it beat T-bills over 3, 6 and 12 months?
- **Size:** weight = ½ × the share of votes won × min(1, 15% ÷ its yearly volatility). The rest earns the T-bill
  rate.
- **Trading:** trades at the next close when a weight moves by 0.10 or more. Cost: 0.1% of each trade.

**Decision: not adopted** (no card in the app). It passed in 2008–2023 (Sharpe 0.71 vs 0.67, worst drop −17% vs
−50%), but in the last 3 years its Sharpe was lower than holding's (0.92 vs 1.03), and the rule needs both periods.
The robustness check was not run, because it only applies to an adopted rule.

## Results
Adopted: **False** · trades: trend 518, buy-and-hold 223

| Period | Strategy | CAGR | Sharpe | Max drawdown |
|---|---|---:|---:|---:|
| older | Core trend | +7.3% | 0.71 | -16.6% |
| older | Buy & hold 50/50 SPY/QQQ | +12.7% | 0.67 | -49.7% |
| recent | Core trend | +11.0% | 0.92 | -10.0% |
| recent | Buy & hold 50/50 SPY/QQQ | +19.2% | 1.03 | -20.8% |
| all | Core trend | +7.9% | 0.74 | -16.6% |
| all | Buy & hold 50/50 SPY/QQQ | +13.7% | 0.72 | -49.7% |

## Year by year

| Year | Core trend | Buy & hold 50/50 |
|---|---:|---:|
| 2008 | -5% | -37% |
| 2009 | +15% | +40% |
| 2010 | +8% | +18% |
| 2011 | -1% | +3% |
| 2012 | +6% | +17% |
| 2013 | +32% | +34% |
| 2014 | +12% | +16% |
| 2015 | -5% | +5% |
| 2016 | -0% | +10% |
| 2017 | +27% | +27% |
| 2018 | -1% | -2% |
| 2019 | +9% | +35% |
| 2020 | +4% | +33% |
| 2021 | +22% | +28% |
| 2022 | -15% | -26% |
| 2023 | +22% | +40% |
| 2024 | +19% | +25% |
| 2025 | +7% | +19% |
| 2026 | +2% | +7% |

## Reading it honestly
- **It is a crash shield, not a return engine.** It lost 5% in 2008 (holding: −37%) and 15% in 2022 (−26%), but it
  trailed in most rising years (2019: +9% vs +35%, 2020: +4% vs +33%) because it waits for proof before buying back.
- **Over 18 years it earned less:** +7.9%/yr against +13.7%/yr for holding. The worst drop was −17% against −50%.
  For someone who would panic-sell in a −50% crash, the smaller drops may matter more than the numbers, but by our
  pre-registered rule it is not better.
- **Compared with crypto:** the BTC/ETH core trend passed because crypto crashes (−75%, −65%) are deep enough to
  outweigh the late re-entries. Stock bear markets have been shorter and shallower since 2009.
