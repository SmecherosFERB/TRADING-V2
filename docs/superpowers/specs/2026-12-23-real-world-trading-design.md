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
