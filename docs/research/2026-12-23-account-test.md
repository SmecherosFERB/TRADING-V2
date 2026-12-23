# Whole-account test — point-in-time S&P 500 members
2017-12-29 → 2026-12-03 · recent period from 2023-12-23 · median of 40 random same-day signal orders
**Beats SPY by the pre-registered rule: True** · Deflated Sharpe (82 trials): 0.98

| | Older | Recent | Whole test |
|---|---|---|---|
| Whole account (as configured) | +19.1% a year · Sharpe 1.54 · max DD -21.5% | +14.3% a year · Sharpe 1.26 · max DD -14.3% | +17.4% a year · Sharpe 1.45 · max DD -21.5% |
| SPY buy & hold | +11.9% a year · Sharpe 0.66 · max DD -33.7% | +17.5% a year · Sharpe 1.09 · max DD -18.8% | +13.8% a year · Sharpe 0.77 · max DD -33.7% |
| 60/40 SPY/IEF | +7.6% a year · Sharpe 0.68 · max DD -21.2% | +11.0% a year · Sharpe 1.11 · max DD -10.6% | +8.7% a year · Sharpe 0.80 · max DD -21.2% |
| Momentum crypto sleeve alone | +64.0% a year · Sharpe 1.36 · max DD -40.1% | +16.7% a year · Sharpe 0.56 · max DD -57.3% | +46.3% a year · Sharpe 1.07 · max DD -57.3% |
| Core book sleeve alone | +7.0% a year · Sharpe 0.73 · max DD -17.0% | +11.6% a year · Sharpe 1.14 · max DD -11.7% | +8.5% a year · Sharpe 0.86 · max DD -17.0% |
| Fast crypto trend sleeve alone | +59.0% a year · Sharpe 1.14 · max DD -74.7% | +31.3% a year · Sharpe 0.94 · max DD -40.4% | +48.6% a year · Sharpe 1.07 · max DD -74.7% |

Sharpe over the orders: older 1.54 (1.26–1.74), recent 1.26 (0.74–1.70); above SPY's in 100% / 92% of the orders; recent return above SPY's in 12%

Costs ×2: +15.4% a year, Sharpe 1.39 / 1.15, beats SPY: True
Costs ×3: +14.0% a year, Sharpe 1.28 / 0.97, beats SPY: False

Typical replay: 1756 signal trades taken, 12788 skipped for cash; edge {"rolling": {"windows": 73, "sharpe_share": 1.0, "return_share": 0.958904109589041, "years": 3}, "bootstrap": {"runs": 2000, "block": 21, "p5": 0.0742, "median": 0.6761, "p95": 1.2544, "share_above_zero": 0.9715}}
