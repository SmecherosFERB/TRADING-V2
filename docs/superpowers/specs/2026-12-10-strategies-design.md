# Strategies with their own settings (design, pre-registered tests)

The user asked:
- keep strategies 1–4 from the evidence list plus Momentum burst, and remove the rest;
- give every strategy its own settings, so strategies never affect each other, each in its own drawer with
  realistic defaults;
- make the settings page tidier.

Written and committed before the new strategies are tested.

## The strategies
| Id | Name | Kind | Markets by default |
|---|---|---|---|
| `pullback` | Trend pullback | daily signals | stocks (crypto off: recent expectancy ≈ 0 in the 2026-12-04 lab) |
| `high52` | 52-week high breakout | daily signals | stocks, crypto |
| `momentum_burst` | Momentum burst | daily signals | stocks, crypto |
| `momentum_portfolio` | Momentum portfolio | monthly / weekly portfolio | stocks, crypto |
| `trend_portfolio` | Multi-asset trend | monthly portfolio | ETFs (US, international, emerging stocks, bonds, gold, commodities, real estate) and BTC, ETH |

**Removed** (they failed our tests, or the user dropped them):
- `vcp`;
- `gap_up`;
- the shorts `breakdown`, `failed_rally` and `break_retest_short`;
- `break_retest`;
- `oversold_bounce`;
- the crypto **core trend**, which is folded into the multi-asset trend: BTC and ETH are two of its assets.

Their stored signals, outcomes and stats stay in the history, with their names still shown.

## Settings that belong to one strategy
- **Where they live:** every strategy's settings are under `strategies.<id>.…`.
- **How they're read:** while the engine works on a strategy (scanning, sizing, odds simulation, tracking outcomes,
  managing open positions, BUY limits), every setting is read first as that strategy's own value
  (`strategies.<id>.<market>.<path>`, then `strategies.<id>.<path>`), and only then as the general value. Nothing a
  strategy changes can reach another one.
- **Signal strategies' own settings:**
  - on/off and markets;
  - risk per trade, max open risk, max positions and max per sector, counting **only its own** positions and BUYs;
  - exit rule per market, maximum holding, chandelier distance;
  - its detection rules (the existing `setups.<id>.…`).
- **Portfolio strategies' own settings:** on/off and markets, capital share, number of holdings, lookback,
  rebalance interval, market filter, and asset list (trend).
- **What stays general:** the account capital, data and universe, schedule, costs, how history and odds are measured,
  news, and the integrations (Alpaca, Crypto Pro).

## Realistic defaults
Taken from the literature and our earlier labs, not fitted to history.
- **Signal strategies:** 0.5% risk per trade, max 2.5% open risk and 4 positions **per strategy**, max 2 per sector.
  Exits: stocks `partial_trail`, crypto `trail_ema20`, the modes our 2026-12-04 lab adopted per market.
- **Momentum portfolio, stocks:**
  - 25% of capital, 10 holdings, equal weight;
  - rank by 12-month return excluding the last month (Jegadeesh & Titman);
  - rebalance monthly;
  - cash while SPY is below its 200-day average (market filter against momentum crashes).
- **Momentum portfolio, crypto:**
  - 10% of capital, 5 holdings, 28-day return (Liu, Tsyvinski & Wu: short-horizon momentum in crypto);
  - rebalance weekly;
  - cash while BTC is below its 200-day average.
- **Multi-asset trend:**
  - 30% of capital split equally over SPY, EFA, EEM, TLT, IEF, GLD, DBC, VNQ, BTC and ETH;
  - each held only while it closes above its 200-day average (≈ the 10-month average of Faber 2007), else cash;
  - checked monthly.

## The settings page
- **Admin → Strategies:** one card per strategy with its switch, what it does, its test result and its key numbers,
  plus a **Settings** drawer holding only that strategy's settings, grouped as Entry rules / Risk & size / Exits
  (or Portfolio), with "Reset to defaults" for that strategy.
- **Admin → Advanced settings:** only general settings, in a fixed order with one-line descriptions — General
  (schedule, universe), History & odds, Costs, Data quality, News, Integrations.
- **Risk profile:** Careful / Normal / Bold sets the risk numbers of all three signal strategies at once.

## Pre-registered checks of the new strategies
- **Data and costs:**
  - research caches: 322 stocks, 2016-11 → 2026-12; 100 coins;
  - ETF daily history from Yahoo;
  - costs as in the app;
  - periods: older vs the last 3 years.
- **Survivorship:** the stock and coin caches hold today's members, so they flatter any stock picker. The fair
  comparison is the **equal-weight portfolio of the same universe**, not the index.
- **Momentum portfolio (each market):** "supported" if its return after costs beats the equal-weight universe (same
  rebalance) in **both** periods.
- **Multi-asset trend:** "supported" if, against equal-weight buy-and-hold of the same assets, its Sharpe ratio is
  higher in **both** periods **and** its maximum drawdown over the whole test is smaller. Trend following promises
  risk reduction, not higher return.
- **The result:** shown on each strategy's card. A strategy that isn't supported stays available (the user asked
  for it), labelled "not supported by our check", with its numbers.

## Results of the pre-registered checks (added after the run; rules above unchanged)
`scripts/portfolios_lab.py`; recent period from 2023-12-10; costs 0.001 (stocks, ETFs) / 0.002 (crypto) per traded
value.

| Strategy | Older | Recent | Rule |
|---|---|---|---|
| **Momentum, stocks** (320 stocks, 2017-12 → 2026-12) | CAGR +13.8%, Sharpe 0.61, max DD −36% | CAGR +57.1%, Sharpe 1.16, max DD −51% | ❌ |
| Equal-weight universe | CAGR +16.2%, Sharpe 0.81 | CAGR +27.9%, Sharpe 1.77 | benchmark |
| **Momentum, crypto** (100 coins, 2017-10 → 2026-12) | CAGR +119%, Sharpe 1.42, max DD −58% | CAGR +7.1%, Sharpe 0.47, max DD −77% | ✅ |
| Equal-weight universe | CAGR +64%, Sharpe 1.01, max DD −87% | CAGR −11.1%, Sharpe 0.20 | benchmark |
| **Multi-asset trend** (10 assets, 2005-10 → 2026-12) | CAGR +7.6%, Sharpe 0.81, max DD −16% | CAGR +6.2%, Sharpe 0.60, max DD −12.5% | ❌ |
| Equal-weight buy & hold | CAGR +9.8%, Sharpe 0.68, max DD −37.5% | CAGR +12.6%, Sharpe 0.86, max DD −15.4% | benchmark |

- **Momentum, stocks: not supported.** It lagged the equal-weight universe in the older period. It beat it in the
  recent one, but with far larger swings (max drawdown −51%). The one jump above 40% among its holdings is a real
  event (AppLovin's earnings, Nov 2024), not a data error.
- **Momentum, crypto: supported.** It beat the equal-weight universe in both periods, but with drawdowns of up to
  −77%: size it small.
- **Multi-asset trend: not supported by the rule.** It had a higher Sharpe in the older period and cut the worst
  drawdown from −37.5% to −16%, but its recent Sharpe (0.60) was below buy-and-hold (0.86) in a strong bull market.
  This is the known trade-off of trend following: it gives up return in long bull markets to avoid the deep falls.

All three stay available, as the user asked. Each card shows its result; "not supported" is labelled as such.
