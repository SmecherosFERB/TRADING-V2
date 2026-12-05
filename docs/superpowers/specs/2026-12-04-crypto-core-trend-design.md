# Crypto core trend (item 1) — design

Date: 2026-12-04 · Status: "make it better" after the list; item 1 first. The how was handed to Claude.

## Why
Trend on each coin's own price (time-series momentum) is the best-documented crypto edge. Managed-futures (CTA) funds
earn most of their returns this way: hold a market while its own trend is up, and be in cash (or short) when it is
down, with position size scaled to volatility. The app has no such "core" holding; it only trades setups, and in a
crash like now it has nothing to offer except "wait".

## The rule (fixed before any result is seen)
- **Coins:** BTC and ETH, half of the core budget each.
- **Trend votes:** each day, for each coin, look at the sign of its return over 20, 60 and 125 days. The trend
  fraction is the share of positive votes (0, ⅓, ⅔ or 1). Long or cash only; no shorts (crypto shorts lost money in
  our tests).
- **Volatility scaling:** weight = ½ × trend fraction × min(1, 50% ÷ the coin's annualised 60-day volatility). This
  is the CTA-style "same risk per coin" rule; the rest stays in cash.
- **Trading:** signals use the close; trades happen at the next close. Positions change only when a weight moves by
  ≥ 0.10, to limit costs. Cost: 0.2% of the traded amount.
- **Benchmark:** buy-and-hold, 50% BTC and 50% ETH, rebalanced monthly, with the same cost.
- **Adoption:** the core trend is shown in the app only if, in **both** the older years and the last 3 years:
  - its Sharpe ratio is higher than buy-and-hold's;
  - its maximum drawdown is smaller;
  - its yearly return (CAGR) is positive.
- Nothing is tuned after the results are seen.

## In the app (only if adopted)
- A "Crypto core trend" card on Today:
  - each coin's trend votes, volatility and target weight;
  - what to do today ("hold 35% of your core budget in BTC" / "move to cash");
  - the change since yesterday.
- A setting for the core budget (% of capital, default 30%). It is separate from the setups' risk budget.
- The research is written up, with an equity curve and a drawdown table.

## Non-goals
Shorts, leverage, more coins (a later test), intraday rebalancing.

## Robustness check (added 2026-12-05, before it was run)
Tool: `backend/scripts/robustness_lab.py` (vectorbt, research-only dependency).
- **Neighbouring settings:** 36 combinations, run in one vectorbt batch:
  - horizons: (10, 40, 90), (20, 60, 125), (30, 90, 180) or (20, 60, 250);
  - volatility target: 35%, 50% or 65%;
  - trade band: 0.05, 0.10 or 0.20.
  A combination "passes" if, in both periods, it has a higher Sharpe and a smaller worst drawdown than
  buy-and-hold.
- **Luck check:** a block bootstrap of the daily returns (blocks of 20 days, 1,000 samples, same days for both
  strategies). We count the share of samples in which the trend's Sharpe beats buy-and-hold's.
- **Verdict "robust":** at least 75% of the 36 combinations pass **and** the bootstrap share is at least 90%.
  Otherwise the card says the result is fragile. The rule itself does not change either way.
