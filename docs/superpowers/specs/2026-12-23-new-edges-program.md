# New edges program: new data, new sources of return — design and pre-registered rules

Date: 2026-12-23, 19:05 UTC. Written and committed **before any backtest below was run**. Goal (user): 7 hours, until
01:55 UTC, to find real-time trades that really earn money; everything in the app may change.

## Why new data
82 variants have been tried on the same daily prices since 2026-12-12. One more on that history proves little. These
tests use data the app never touched, and rules taken from published papers, not tuned here.

| Data | Source | What it adds |
|---|---|---|
| Every USDT coin Binance ever listed, dead ones included (daily) | data.binance.vision (official, public) | a crypto universe as it was on each day |
| Perpetual-futures funding, every 8 h since 2020 | same | the carry of being long spot and short the future |
| 1-minute bars of SPY, QQQ and other ETFs, 2007 → 2026-03 | public Hugging Face set built from Finnhub, no licence stated: private research only, never committed or shipped | intraday strategies |
| Daily bars of every US stock, dead ones included | aggregated from the same files | stocks beyond the S&P 500 |

What already looks dead from the literature, and is not tested: BTC's 21:00–23:00 UTC window (a round trip a day costs
more than it earns at retail fees); insider clusters (most of the gain comes before the filing is public); opening-range
breakouts on "stocks in play" (needs live volume of the whole market, which is not free).

## Candidates (settings from the papers, fixed here)
- **C0, an audit, not a new idea.** The app's own crypto momentum (28 days, 5 coins, buffer 2, weekly, BTC above its
  200-day average, volatility brake 60%) on a point-in-time universe: the 50 coins with the highest median 30-day
  volume that day, listed ≥ 90 days, no stablecoins, wrapped, fiat or leveraged tokens. The README has always said its
  result is flattered by today's coin list; this measures by how much.
- **C1, crypto trend ensemble** (Zarattini, Pagani & Barbon 2025). Donchian channels of 5, 10, 20, 30, 60, 90, 150, 250
  and 360 days on closes; in at a new high, out at a close under a stop that only rises (channel middle); the average
  of the nine, sized to 25% ÷ 90-day volatility (at most 200%, and never more than 100% of the sleeve in total: no
  borrowing); the 20 coins with the highest median 30-day volume (≥ $2M), listed ≥ 365 days, chosen monthly; daily;
  size changes under 20% are not traded.
- **C2:** C1 on BTC and ETH only (half each): what a small account can really trade everywhere.
- **I1, intraday momentum on SPY** (Zarattini, Aziz & Barbon 2024). Every half hour from 10:00 to 15:30 New York: long
  above the upper edge of the noise area (14-day average move from the open at that minute, gap-adjusted), short below
  the lower edge; out when the price is back inside the edge or crosses VWAP; flat at the close. Size: 2% ÷ 14-day
  volatility. The app version is capped at **100%** (no leverage); the paper's 400% cap is reported for comparison.
- **I2:** I1 on QQQ, same rules.
- **P1, drift after news** (Bernard & Thomas 1989; Gervais, Kaniel & Mingelgrin 2001). All US stocks, dead ones
  included, price ≥ $5 and ≥ $10M a day (50-day median before the event): opens ≥ 5% above the last close, closes above
  its open, volume ≥ 3× the 50-day average. Bought at the next open, sold at the close 40 trading days later. 20 slots
  of 5%, the biggest volume ratio first. Prices repaired for splits.
- **F1, funding carry:** long spot, short the perpetual, BTC and ETH, held while the average funding of the last 7 days
  is above 5% a year; capital split 80% spot / 20% margin.

## Costs
Per side. Crypto 0.20% (fee + slippage; Alpaca charges up to 0.25% + spread, Binance 0.10%); intraday SPY/QQQ 0.5 basis
points (commission-free, half the spread and a little slippage: a 1-cent spread on a $600 share is 0.17 bp); stocks in P1
0.10%; carry 0.10% spot, 0.05% future. Everything again at **double** cost.

## Rule 1: does a candidate deserve a place?
All of these, on the candidate alone, after costs, over T-bills:
1. Sharpe ≥ 0.5 in the older part and ≥ 0.5 in the recent part (2023-12-23 →), and ≥ 0.3 in both at double costs.
2. The mean daily excess return has a t-statistic ≥ 3 over the whole test (Harvey, Liu & Zhu 2016: the bar for a new
   factor after everyone has tried hundreds).
3. For I1 / I2 the months after the paper's sample (2024-05 → 2026-03) must be above zero: nobody could tune on them.
C0 keeps its place only if its point-in-time Sharpe is ≥ 0.5 in both parts. Otherwise it is replaced by the best
candidate that passes, or its money goes to the Core book.

## Rule 2: does the whole account get better?
Same as the amended rule of the Core book design: 40 random signal orders, median Sharpe higher in both periods at ×1
and ×2 costs, ≥ 60% paired wins in all four, worst drop at most 1 point deeper. Each crypto candidate that passes
replaces crypto momentum at the same 10%. An intraday candidate uses 20% of capital, taken from the signal strategies'
cash. Trials go from 82 to 88 (C1, C2, I1, I2, P1, F1; more if a second round is written here first).

## What gets built for whatever passes
A live engine: real-time prices, decisions at the right minute, orders to Alpaca paper, its own record compared with the
backtest, a kill switch. If nothing passes, nothing is added, and the README says so.
