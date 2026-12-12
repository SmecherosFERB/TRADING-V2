# Upgrade program: honest answers, protected money — design and pre-registered rules

Date: 2026-12-12. Written and committed **before** any code or test run of these upgrades. The user asked to
"repair and upgrade everything". The goal is not a bigger promise; it is (a) to know whether the app beats simply
holding SPY, (b) to stop it from asking for money you don't have, (c) to stop a strategy that has stopped working,
and (d) to measure real fills before real money.

## U1. One cash budget across all strategies
Today the portfolios reserve 75% of capital and each signal position may be worth up to 25% of capital; nothing
checks the total, so following every instruction can need more cash than you have.

- **Free cash** = capital − the capital shares of the portfolios that are on − the value of open signal positions
  (entry × quantity) − the value of BUYs already allocated today (highest rank first).
- A BUY worth more than the free cash is resized down to it; if that is under a quarter of its size it becomes
  **WAIT** ("Not enough free cash: …"). Shorts are not sized against cash (none are enabled).
- Setting `account.reserve_portfolios` (default on): whether the portfolios' shares count as spent. Off for someone
  who uses the signals only. Setting `account.cash_check` (default on) switches the whole check off.

## U2. The whole-account test
`scripts/account_lab.py` replays the whole app as configured, 2017-12 → today:
- the portfolios as daily sleeves at their capital shares (momentum stocks/crypto with the brake settings,
  multi-asset trend, fast crypto trend), re-set to their shares at each month end (as the app sizes them from the
  capital setting);
- the signal strategies' trades (stocks and crypto, the live exit rule and costs) with each strategy's own limits
  (risk 0.5%, 4 positions, 2.5% open risk) **and the U1 cash budget**, booked when they exit;
- uninvested cash earns nothing.

Reported next to **SPY buy-and-hold** and a **60/40 SPY/IEF** mix: CAGR, volatility, Sharpe, Sortino, max drawdown,
worst year, monthly returns, and the **Deflated Sharpe Ratio** (Bailey & López de Prado 2014).
- **Number of trials for the DSR: 60**, a deliberate overcount of the variants tested in this project's labs since
  2026-12-03 (setups, exits, filters, shrinkage, gates, portfolios, brakes, lookbacks, score weights).
- **Verdict (fixed now):** "beats SPY" only if the account's Sharpe is higher than SPY's in **both** periods (older,
  last 3 years) **and** its max drawdown is smaller. Otherwise the app says plainly that, as tested, it does not beat
  holding SPY. The verdict and numbers go on the Stats page.

## U3. Historical S&P 500 membership (survivorship)
Source: github.com/hanshof/sp500_constituents (S&P 500 members on every change date since 1996, last row
2025-08-23; after that the last list is used).
- Measured before any test: 678 stocks were members at some time since 2016-11; 175 have left; **the research cache
  holds 0 of those 175**; 75 of its 322 stocks were never members.
- Fix: download daily bars for every member since 2016-11 (Yahoo, then Stooq). A delisted company is often missing
  at free sources: the coverage (share of member-days with prices) is reported, not hidden.
- In the stock tests, a trade or a momentum pick counts only if the stock **was a member on that day**
  (point-in-time). The momentum benchmark becomes the equal-weight point-in-time member universe.
- **The same adoption rules as before are re-run on this data, unchanged:** a signal strategy is "supported" on stocks
  if its expectancy after costs is positive in both periods; stock momentum if it beats the equal-weight universe in
  both periods. Labels in the app follow the new results, whichever way they go.

## U4. Strategy health check and kill switch
- **Signal strategies (pause rule, fixed now):** once a strategy has **≥ 30 closed live-tracked trades**, its new
  BUYs become WAIT ("Paused by the health check: …") if its live average R is **below 0** and below its backtest
  expectancy (recent period) by more than **2 standard errors**. It is a check, recomputed every time: it lifts by
  itself when live results recover. A per-strategy setting turns the pause off (default on).
- **Portfolios (warning only):** after **≥ 6 months** live, a warning when the portfolio is behind its benchmark
  **and** its live drawdown is deeper than its backtest worst drawdown.
- Shown on Stats → Strategies and on the strategy's card in Admin.

## U5. Your real costs
- `costs.fx_pct`: currency conversion on each stock trade (e.g. lei/euro → USD), added to the stock cost per traded
  value everywhere the app simulates or tracks trades. Default 0.
- `costs.per_order_usd`: a fixed fee per order; shown in each BUY's plan as a share of the position, and added to the
  tracked trades' cost. Default 0.
- `account.tax_pct`: tax on realised profit; the account value shows "after tax (estimate)". Default 0 — the user
  sets their own rate; the app does not give tax advice.

## U6. Automatic paper fills (Alpaca)
- After each stocks run and on the Connections page: orders the app sent to Alpaca paper are read back. A filled
  entry becomes a recorded position (its real fill price, quantity and date); a filled stop or target closes it.
- **Slippage** = fill price vs the plan's entry, in % and in R, per order and on average, on the Alpaca card. After
  ≥ 30 fills the app suggests that average as the stock cost setting.

## U7. Factor lab (does a predictor predict?)
`scripts/factor_lab.py` tests any per-trade number (score parts, odds, liquidity, …) as a predictor of the trade's
R: monthly Spearman information coefficient (IC), its t-statistic, and the average R by quintile.
- **Rule (fixed now):** a number "predicts" only if its mean monthly IC is > 0 with t ≥ 2 **in both periods** and the
  top quintile's average R beats the bottom's in both periods. Only a number that passes may be used to rank BUYs.

## Order of work
U1 → U2 (needs U1) → U3 → U4 → U5 → U6 → U7. Each step: tests first, then code, commit.
