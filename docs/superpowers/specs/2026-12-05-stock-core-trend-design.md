# Stock core trend (SPY / QQQ) — design

Date: 2026-12-05 · Status: asked in conversation ("start the stock core trend for SPY/QQQ"). The how was handed to
Claude.

## Why
Absolute ("time-series") momentum is the best-documented trend rule for stock indexes. Hold the index while its
return beats cash; otherwise sit in cash. Antonacci's dual momentum worked both before and after it was published,
mostly by avoiding large bear markets. The app already has this for crypto (BTC/ETH). Stocks have only the setups.

## The rule (fixed before any result is seen)
- **Assets:** SPY and QQQ, half of the core budget each. Cash earns the T-bill return, using BIL (a T-bill ETF)
  as a proxy.
- **Trend votes:** each day, for each ETF, compare its return over 63, 126 and 252 trading days (3, 6, 12 months)
  with BIL's return over the same period. The trend fraction is the share of horizons where the ETF beat cash.
- **Volatility scaling:** weight = ½ × trend fraction × min(1, 15% ÷ the ETF's annualised 60-day volatility); the
  rest earns the T-bill return.
- **Trading:** signals use the close; trades happen at the next close, only when a weight moves by ≥ 0.10. Cost:
  0.1% of the traded amount (the app's stock cost).
- **Benchmark:** buy-and-hold, 50% SPY and 50% QQQ, rebalanced monthly, with the same cost.
- **Data:** the longest Yahoo history (the test starts once all three have 252 days, about mid-2008, so it includes
  the 2008 crash).
- **Split:** older years vs the last 3 years.
- **Adoption:** the stock core is shown in the app only if, in **both** periods:
  - its Sharpe ratio is higher than buy-and-hold's;
  - its maximum drawdown is smaller;
  - its CAGR is positive.
- **Robustness (same rule as crypto):**
  - nearby settings: horizons (21, 63, 126), (63, 126, 252) or (126, 252); volatility target 10%, 15% or 20%;
    band 0.05, 0.10 or 0.20 (27 combinations);
  - verdict "robust" if ≥ 75% pass the adoption test and ≥ 90% of 1,000 block-bootstrap samples favour the
    trend on Sharpe;
  - the card shows the verdict.

## In the app (only if adopted)
A "Stocks core trend" card next to the crypto one, with its own budget setting (Admin → Settings → Core trend,
default 30% of capital; 0 hides it). The engine is shared with the crypto core (`core_trend.py`), with
per-market parameters.

## Non-goals
Leverage, shorting the index, more ETFs or bonds (a later test).
