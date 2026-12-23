# Real-world trading round: honest record, correlated risk, real taxes, alerts — design and pre-registered rules

Date: 2026-12-23. Written and committed **before** any code or test of these changes. Source of the ideas: the
user's research note "Semnale crypto și acțiuni profitabile" (Dec 2026), checked against what the app already does.

## G1. Tamper-proof signal journal
Serious signal records are saved before they are shown, with a timestamp, and can't be edited afterwards.
- Every new signal (and every closed tracked outcome) is appended to a `journal` table: time, kind, signal id,
  symbol, setup, entry, stop, target, action, and a SHA-256 hash of (previous hash + this entry). Rows are never
  updated or deleted by the app.
- A verify function recomputes the chain; Stats shows "Signal journal: N entries, chain intact since <date>" or which
  entry broke it. Export as CSV.

## G2. Total crypto exposure cap (correlated risk)
Altcoins move with Bitcoin, so several crypto BUYs are close to one bet.
- **Rule (risk control):** the value of open crypto signal positions plus today's crypto BUYs may not exceed
  `account.crypto_cap_pct` of capital **minus** the crypto portfolios' shares that are on. A crypto BUY above it is
  cut or waits ("Crypto cap: …"). Candidate value: **35%** of capital.
- **Pre-registered check:** whole-account test (point-in-time stocks, fixed window 2017-12-29 →), configured app with
  the cap vs without. The cap is **on by default** only if the whole-test maximum drawdown is smaller **and** the
  Sharpe is not lower by more than 0.05 in either period. Otherwise it is available but off by default.
- Trials for the Deflated Sharpe: 70 → 71.

## G3. Tax per market
Crypto and stocks are taxed differently (the user's note cites, for Romania from 2026: crypto 16%; stocks through a
foreign broker 16%, through a Romanian broker 3% or 6%; to be checked by the user — the app gives no tax advice).
- `account.tax_pct_stocks` and `account.tax_pct_crypto` replace the single tax rate (a saved single rate is copied to
  both once). The after-tax estimate applies each to that market's realised profit.

## G4. Monte Carlo drawdowns and profit factor
The one historical path understates how bad a drawdown can get.
- In the whole-account test: shuffle the order of the signal trades' results 2,000 times (portfolio sleeves as they
  were) and report the median and the 95th-percentile worst drawdown of the signal part; profit factor (gross profit ÷
  gross loss) of the signal trades taken. Shown on the Stats card. Information only; no adoption rule.

## G5. Automatic look-ahead test
- A test computes each setup's signals and plans on the price history cut at day t and checks they are identical to
  the ones computed on the full history for the same day, for many days and every setup (as Freqtrade's
  lookahead-analysis does). A failure means a setup used future data.

## G6. Alerts and a stale-data alarm
- Push alerts to your phone through ntfy (free, no account; you choose a private topic name): new BUYs, SELL alerts on
  your positions, a failed run, and the stale-data alarm. Off until a topic is set; nothing about you is sent.
- **Stale-data alarm:** after each run, if the newest stored bar of the benchmark (SPY / BTC) is older than expected
  for the session (stocks: more than 3 trading days behind; crypto: more than 2 days), the run is marked with a
  warning, Health shows it, and an alert is sent.

## Order
G5 (safety of everything else) → G1 → G3 → G4 → G2 (needs G4's run) → G6.

## Results (added after the runs; rules above unchanged)
`scripts/account_lab.py`, 2026-12-23, point-in-time stocks, window 2017-12-29 → 2026-12-03, recent period from
2023-12-23 (the 3-year cut moves with the date, so the numbers differ slightly from the 2026-12-13 run).

**G2 — crypto cap (35%):**

| | Max DD (whole test) | Sharpe older | Sharpe recent | Whole test |
|---|---|---|---|---|
| Without the cap (as configured) | −21.89% | 1.61 | 1.10 | +21.6% a year, Sharpe 1.44 |
| With the cap | **−21.92%** | 1.66 | 1.41 | +23.7% a year, Sharpe 1.58 |

**Not adopted:** the rule needs a smaller maximum drawdown and the cap's was 0.03 points larger — the account's
worst drop comes from the crypto portfolios, which the cap doesn't limit. Its Sharpe was clearly higher, especially
recently, but changing the rule after seeing the result would be the overfitting this project guards against. The cap
stays available (Admin → Settings → Trade plan), off by default; a future round may pre-register it as a Sharpe rule.

**G4 — Monte Carlo and profit factor (as configured):** signal trades' profit factor 1.37; their drawdown in this
history −13.0% of the account; in 2,000 random orders median −10.2%, worst 5% −15.9%.

**Whole account as configured:** +21.6% a year, Sharpe 1.44, max drawdown −21.9% vs SPY +13.8%, 0.77, −33.7%; beats
SPY by the 2026-12-12 rule (recent Sharpe 1.10 vs 1.09 — only just). Deflated Sharpe 0.99 with 71 trials.

## G8. Go-live checklist (added 2026-12-23, criteria fixed before the code)
The app says "Ready for small real money" only when **all** required items hold, measured from your own data:
1. **Paper trading on:** Alpaca on, sending automatically, portfolios too.
2. **Time:** at least 90 days since the first paper fill.
3. **Fills:** at least 30 synced paper fills.
4. **Slippage:** average entry slippage measured (≥ 30 fills) and, doubled for the round trip, not above the stock
   cost setting (commissions + slippage + currency).
5. **Live results:** at least 30 closed live-tracked signal trades, with an average above 0R.
6. **Health:** no signal strategy paused by the health check and no portfolio warning.
7. **Record:** the signal journal is intact.
8. **Data:** the last run of each market neither stale nor with disputed prices.
Information only (not required): tax rates set; crypto cap on/off. "Small real money" means an amount you can afford
to lose entirely; the app never moves real money itself.

## G9. Robustness to nearby settings (added 2026-12-23, fixed before any run)
A result that holds only at the exact settings chosen was probably fit to the past. The whole-account test is re-run
with each main portfolio setting moved about 25% down and up, one at a time (8 runs):
- multi-asset trend `sma_days` 200 → 150 / 250
- fast crypto trend `lookback_days` 28 → 21 / 35
- crypto momentum `lookback_days` 28 → 21 / 35
- crypto momentum `holdings` 5 → 4 / 6
**Verdict (information only — no setting is changed by this, and the best neighbour is NOT adopted):** "robust" if at
least 6 of the 8 runs still beat SPY on the whole test (higher Sharpe and a smaller worst drop); "fragile" otherwise.
Both outcomes are reported on the Stats card. The trial count stays 71 because nothing is selected from these runs.

### G9 results (2026-12-23)
| Setting moved | A year | Sharpe | Worst drop | Beats SPY |
|---|---|---|---|---|
| As configured | +21.6% | 1.44 | −21.9% | yes |
| Multi-asset trend 150 / 250 days | +20.9% / +20.5% | 1.40 / 1.38 | −22.7% / −22.6% | yes / yes |
| Fast crypto trend 21 / 35 days | +21.3% / +21.5% | 1.44 / 1.45 | −17.9% / −17.9% | yes / yes |
| Crypto momentum 21 / 35 days | +22.5% / +22.9% | 1.47 / 1.53 | −21.9% / −21.6% | yes / yes |
| Crypto momentum 4 / 6 coins | +21.9% / +23.1% | 1.47 / 1.52 | −22.4% / −21.4% | yes / yes |

**Robust: 8 of 8** still beat SPY (SPY: Sharpe 0.77, worst drop −33.7%); Sharpe between 1.38 and 1.53. Both
neighbours of the fast crypto trend had a smaller worst drop than the chosen 28 days; by the rule above this is not
acted on (picking the best neighbour after seeing it would be fitting to the past).

## G10. Price cap on stock BUY orders (added 2026-12-23, fixed before looking at any gap data)
Today a stock BUY goes to Alpaca as a market order at the open, or a buy-stop that fills at any price if the open
gaps through it. A gap makes the real risk to the stop larger than planned. Candidate: cap the price at the planned
entry + **0.25 R** (buy-stop → stop-limit; market → limit), so a bigger gap simply isn't bought.
Test: the backtest's stock signal trades as configured (point-in-time S&P 500 members), each with how far its fill
landed past the planned entry in planned R (`gap_r`). **Adopt (cap on by default) only if** the trades with
`gap_r > 0.25` have an average R at or below zero in BOTH periods (older / recent 3 years) — i.e. skipping them
skips losers. Otherwise the cap stays available as a setting, off. Information: how many trades gap that far.

### G10 results (2026-12-23)
Stock signal trades as configured, point-in-time members (pullback 12,413 + momentum burst 7,510 simulated trades):

| | Gapped > 0.25 R past the entry | The rest |
|---|---|---|
| Older | 871 trades, **+0.135 R** | 11,639 trades, +0.085 R |
| Recent 3 years | 604 trades, **−0.046 R** | 6,809 trades, +0.060 R |

**Not adopted:** the gapped trades averaged above zero in the older period (better than the rest), so capping would
have skipped winners for most of the history; the rule needed both periods at or below zero. The cap is available in
Admin → Connections ("Price cap on BUY orders"), off. Worth re-checking in a year: the recent period leans the other way.

## G11. How reliable is the edge over SPY? (added 2026-12-23, information only, fixed before any run)
- **Rolling 3-year windows** (start every month): the share of windows in which the account's Sharpe is above SPY's,
  and the share in which its total return is above SPY's.
- **Block bootstrap** of the daily returns (account and SPY resampled together in 21-day blocks, 2,000 runs, fixed
  seed): the 5th–95th percentile range of (account Sharpe − SPY Sharpe), and the share of runs above zero.
Reported on the Stats card as they come out; no setting changes from it. Plain reading fixed in advance: a range whose
lower end is above zero = "the edge is unlikely to be luck"; a range that includes zero = "the edge may be luck".

### G11 results (2026-12-23, as configured)
- 73 rolling 3-year windows (2017-12 → 2026-12): the account's Sharpe higher than SPY's in **99%**, its total return
  higher in **96%**.
- Block bootstrap (21-day blocks, 2,000 runs): account Sharpe − SPY Sharpe, 5th–95th percentile **+0.06 to +1.29**,
  above zero in 96% of runs. By the reading fixed above: **the edge is unlikely to be luck** — within this history.
  Caveats that remain: crypto momentum uses today's coin list (survivorship; without it the account still had Sharpe
  1.36 vs SPY 0.77), and a backtest is not a forecast.

## G12. Does the edge survive higher costs? (added 2026-12-23, information only, fixed before any run)
The whole-account test with trading costs doubled (stocks 0.2%, crypto 0.4% a round trip) and tripled (0.3% / 0.6%).
Reading fixed in advance: "survives realistic costs" if the doubled-cost run still beats SPY by the full rule (higher
Sharpe in both periods and a smaller worst drop); the tripled run is reported as a stress figure. No setting changes.

### G12 results (2026-12-23)
| Costs (round trip) | Whole test | Last 3 years | Beats SPY by the rule | Bootstrap 90% range of the Sharpe lead |
|---|---|---|---|---|
| As set: 0.1% stocks / 0.2% crypto | +21.6%, Sharpe 1.44 | Sharpe 1.10 | yes | +0.06 to +1.29 |
| Doubled: 0.2% / 0.4% | +19.8%, Sharpe 1.34 | Sharpe **0.98** | **no** (SPY recent 1.09) | −0.05 to +1.19 |
| Tripled: 0.3% / 0.6% | +18.9%, Sharpe 1.28 | Sharpe 0.96 | no | −0.13 to +1.13 |

**Does not survive doubled costs** by the reading above: over the whole test the account stays far ahead (rolling
3-year Sharpe higher in 95% / 93% of windows), but its recent lead over SPY disappears. Consequence (a safety limit
added after seeing this, so it can only make the app more cautious): the go-live checklist gets a required item
**"Your costs within what the backtest passed with"** — stock cost incl. currency conversion ≤ 0.1% and crypto cost
≤ 0.2% a round trip. With higher real costs, the honest advice is that holding SPY may do as well.

## G13. Trade less: no-trade band and momentum hold buffer (added 2026-12-23, fixed before any run)
G12 showed the recent edge depends on costs. Two standard ways to trade less, tested in the whole-account test:
- **T — no-trade band:** at a rebalance, a holding that stays in the portfolio is left alone while its weight is within
  ±20% of its target (only new picks, exits and larger drifts are traded). All portfolios.
- **B — T + hold buffer:** additionally, a momentum holding is kept while it still ranks within the top
  `holdings + 2` (crypto: top 7 instead of 5; stocks momentum is off).
**Adopt** a variant only if its whole-account Sharpe is higher than as configured in BOTH periods (older / recent),
both at the configured costs AND at doubled costs, and its worst drop is not more than 1 point deeper. Both pass → the
one with the higher recent Sharpe at doubled costs. Trials: 71 → 73.

### G13 status (2026-12-23)
**Not run to completion — stopped at the user's request.** The no-trade band (`account.rebalance_band_pct`) and the
momentum hold buffer (`hold_buffer`) exist in the engine and the account lab, both **off (0) by default**, so nothing
in the app changed. Run the six backtests (as configured, T, B — each at normal and doubled costs) and apply the rule
above before turning either on.
