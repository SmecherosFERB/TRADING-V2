# New edges program: new data, new sources of return — design and pre-registered rules

Date: 2026-12-23, 19:02 UTC. Written and committed **before any backtest below was run**. Goal (user): 7 hours, until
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

## Results 1: crypto candidates (19:07 UTC; 604 coin lives, 212 of them dead, 2018-07 → 2026-11)
Excess Sharpe over T-bills.

| | Older | Recent | t | A year (recent) | Worst drop | ×2 older / recent | Rule 1 |
|---|---|---|---|---|---|---|---|
| BTC held | 0.84 | 0.36 | 2.0 | +30.4% (+10.9%) | −76.6% | | |
| **C0 the app's crypto momentum** | 0.68 | **−0.79** | 0.4 | −0.9% (**−34.9%**) | −79.5% | 0.62 / −0.88 | **fail** |
| C1 ensemble, 20 coins | 1.03 | 0.10 | 2.0 | +7.6% (+4.8%) | −10.0% | 0.93 / −0.04 | fail |
| C2 ensemble, BTC + ETH | 1.35 | 0.32 | 2.9 | +15.6% (+7.7%) | −14.3% | 1.26 / 0.19 | fail (recent) |
| F1 carry | 6.39 | 0.15 | 11.9 | +8.8% (+4.4%) | −1.3% | 4.58 / −2.59 | fail (the premium is gone) |

**C0 was checked twice, because it overturns an earlier result.** The same code on the app's own list of today's coins
gives +45.5% a year (Sharpe 0.99); on the coins as they were, −0.9%. With the 20, 50 or 100 biggest coins the recent
Sharpe is −0.28, −0.79, −1.05. The profit in the README came from choosing among coins already known to have survived.

## Amendment: three corrections to the whole-account test (written before any corrected number was seen)
Finding C0 led to a review of the test itself. It flatters the app in three ways:
1. **Crypto signals and crypto momentum use today's coin list.** → the archive's coins, dead ones included; a coin
   counts only on days it was among the 100 with the highest median 30-day volume (the app takes the 100 biggest by
   market value today; volume is the closest thing known for the past) and at least 90 days old.
2. **Open signal trades are not valued until they close**, while SPY is valued every day: the curve looks calmer than
   it was. → every open trade is valued at every close.
3. **A trade still open when the share or coin stops trading is dropped.** → closed at the last price.
These make the test harder, never easier. Every earlier headline number is replaced by the corrected one, whatever it is.

**Then, fixed now, each part of the app is judged on the corrected data:**
- A signal strategy stays on in a market only if its average trade is above 0 R in both periods at normal **and** at
  double costs (the rule used on 2026-12-13).
- Crypto momentum failed Rule 1 and is switched off; its 10% goes to the Core book as written above.
- The fast crypto trend (BTC and ETH, no choice among coins, so no such bias) stays on only if its excess Sharpe is
  ≥ 0.3 in both periods; otherwise its 10% goes to the Core book as well.

## Results 2: the corrected judgement of the app (19:12 UTC)
Average R per trade (older / recent), ×1 and ×2 costs:

| | ×1 | ×2 | the app said (recent) | verdict |
|---|---|---|---|---|
| Crypto 52-week high | 0.903 / 0.045 | 0.895 / 0.035 | 0.36 | stays (barely) |
| Crypto momentum burst | 0.472 / 0.081 | 0.456 / 0.065 | 0.34 | stays |
| Stocks momentum burst | 0.111 / 0.047 | 0.090 / 0.027 | 0.038 | stays |
| Stocks pullback | 0.074 / 0.053 | 0.050 / 0.029 | 0.056 | stays |
| Fast crypto trend (excess Sharpe) | 1.31 / 0.79 | 1.28 / 0.72 | | stays |

None of the recent averages is far enough from zero to be sure (t = 0.3, 1.4, 1.5, 2.3).

**Whole account, corrected** (median of 40 orders; Sharpe older / recent):

| | Sharpe | A year | Recent, a year | Worst drop |
|---|---|---|---|---|
| Reported until today | 1.54 / 1.26 | +17.4% | +14.3% | −21.5% |
| **The same settings, corrected test** | **0.93 / 0.37** | **+11.1%** | **+4.0%** | −23.4% |
| After the decisions (crypto momentum off, Core book 40%) | 0.95 / 0.64 | +11.4% | +7.1% | −23.7% |
| SPY | 0.66 / 1.09 | +13.8% | +17.5% | −33.7% |

The second change was decided by the rule above, not by this table (by the variant rule it wins only in the recent half).

## Results 3: intraday momentum (19:17 UTC)
SPY fails (recent Sharpe 0.25). **QQQ passes Rule 1** (2011-03 → 2026-03): 1.12 / 0.95, t 4.2, ×2 0.83 / 0.71, after the
paper 0.84; worst drop −10.2%.

### Extra checks for I2 (written before running them; they can only take the pass away)
One of two tickers passing may be luck. QQQ traded as QQQQ before 2011-03-23 and was missing from the first run, so
2007-04 → 2011-03 has never been looked at. I2 is adopted only if all of these hold:
1. **Unseen period:** excess Sharpe ≥ 0.5 on QQQQ 2007-04 → 2011-03 at normal costs, and ≥ 0.3 without its best 10 days.
2. **Late fills:** filled 1 minute later than assumed, Sharpe ≥ 0.5 older and recent.
3. **Nearby settings:** window 10 / 20 / 30 days and decisions 10 / 15 minutes off the half hour (one change at a time):
   at least 4 of the 5 keep Sharpe ≥ 0.5 in both periods.
4. **Data:** the minute file's daily closes agree with another source (median difference < 0.1%).
IWM, DIA and SMH are run for information only and cannot be adopted.

## Results 4: P1, first run void
The first run gave an average trade of +232,894%: a data error, not a result. It is diagnosed and re-run below with the
same rule; nothing about the candidate changes.

## Results 5: the extra checks for I2, and P1 again (19:23 UTC)
**I2 (QQQ intraday) is not adopted.** Check 1 fails: on the unseen years 2007-04 → 2011-03 its Sharpe is 0.41 (needed
0.5), 0.19 at double costs and −0.31 without its best 10 days. Checks 2 (1 minute late: 1.03 / 0.57), 3 (4 of 5 nearby
settings) and 4 (daily closes agree to 0.018%) pass. IWM −1.04 and DIA −0.31 recently say the same: no general effect.
A close miss is still a miss; the bar was fixed first.

**P1 (drift after news) fails.** The broken first run had bought ZVZZT and its siblings, the fake symbols exchanges use
to test their systems. Without them: older 0.04, recent −0.40, average trade +0.24% / −1.52%.

**Round 1 is closed: six candidates, none adopted.** One part of the app was found to be worthless (crypto momentum).

## Round 2: the idle half of the account (written 19:26 UTC, before any run)
The corrected test shows where money is lost for sure, not maybe: cash that waits for signals earns nothing.
The base is the account after the decisions above (crypto momentum off, Core book 40%).

| | Change |
|---|---|
| B1 | idle cash earns T-bill interest (BIL), 0.05% per amount moved in or out |
| E1 / E2 | B1 with the Core book at 60% / 80% |
| E3 | B1, but idle cash is in SPY while SPY closed above its 200-day average, else in BIL |
| E4 | the same with the volatility curve instead: in SPY while VIX closed below VIX3M (CBOE data) |

- E3 and E4 act one day after the close they look at; 0.05% per side on every switch and every amount moved. ×2 costs
  double these too.
- **Harder yardstick:** Sharpe *above T-bills* from here on, otherwise holding bills would look like skill.
- B1 is adopted if its excess Sharpe is higher in both periods at both cost levels (it is interest, not a forecast).
- E1–E4 are compared with B1 by the amended rule: higher median excess Sharpe in both periods at ×1 and ×2, at least 60%
  of the paired orders won in each, worst drop at most 1 point deeper. If several pass, the highest *older* Sharpe wins.
- Every one of these also raises or lowers plain stock-market exposure, so SPY's own numbers stand next to them.
- Trials: 82 + 6 (round 1) + 5 = 93.

## Results 6: round 2 (19:36 UTC; Sharpe above T-bills, older / recent, medians of 40 orders, ×1 costs)
| | Sharpe | A year | Recent, a year | Worst drop | ×2 | Verdict |
|---|---|---|---|---|---|---|
| Base (Core 40%, signals the rest) | 0.83 / 0.29 | +11.4% | +7.3% | −23.7% | 0.74 / 0.23 | |
| B1 idle cash in T-bills | 0.82 / 0.29 | +11.2% | +7.3% | −24.0% | 0.73 / 0.21 | reject |
| E1 Core 60% | 0.80 / 0.48 | +11.6% | +9.8% | −22.9% | 0.71 / 0.39 | reject |
| **E2 Core 80%** | **0.87 / 0.69** | **+12.8%** | **+12.1%** | **−21.7%** | 0.80 / 0.61 | **adopt** |
| E3 idle in SPY above its 200-day average | 0.82 / 0.31 | +11.3% | +7.6% | −24.2% | 0.71 / 0.17 | reject |
| E4 idle in SPY while VIX < VIX3M | 0.75 / 0.28 | +10.7% | +7.2% | −25.3% | 0.66 / 0.18 | reject |
| SPY | 0.57 / 0.81 | +13.7% | +17.4% | −33.7% | | |

**The premise was wrong:** only 3.6% of the account was idle, not half. Signal trades held 46% of it, and earned about
nothing. That is why E2 wins: it takes the money from them. E2 was then checked against the base without any cash
parking, which is what would ship (not foreseen in the plan, added as trial 94): adopted there too (paired wins 0.70 /
1.00, ×2 0.75 / 1.00).

## Round 3: do the signals know anything? (written before any run)
Every signal strategy that is on (stocks: pullback, momentum burst; crypto: 52-week high, momentum burst), unchanged.
1. **Unseen years (stocks).** All tests so far start in December 2016. The new daily file has every US stock from 2007,
   dead ones included: signals from 2008-01 to 2016-11 on point-in-time S&P 500 members, never looked at before.
2. **Random entries.** For every trade, 20 random days on which the same stock or coin was in the same list, in the same
   calendar year and with the same market state (benchmark above or below its 200-day average), entered at the next open
   with the same stop distance, the same exit rule and costs. If the signal is worth something it beats its own random
   twins; if not, its profit was the market's.

**A strategy keeps its capital in a market only if** (a) its average trade beats its random twins with t ≥ 2 over all
years it has data for, counted by calendar week (trades of one week are one observation), and (b) for stocks its average
R in the unseen years is above 0. Otherwise it is switched off by default and its share goes to the Core book. It stays
in the app and can be switched on; its page says what was found.
Trials: 94, no new variant (nothing is chosen, only removed).

### Round 3, first run void: the random twins had hindsight (19:40 UTC)
The first run said random entries beat the stock signals by 0.04–0.10 R (t −4.7 and −7.2). That is a fault of the
control, not of the signals: a stock only signals after it has risen, so random days *from the same year of the same
stock* include the rise before the signal, which nobody could have known. **Amended control, everything else as written:**
the twins are 20 random *other* stocks or coins that were in the list on the *same day*, entered at the same next open,
with the same stop in multiples of their own average daily range (ATR), the same exit rule and costs. Same day also means
same market state. This change can only help the signals compared with the void run.

## Results 7: round 3, signals against chance (19:45 UTC)
One more correction in the signals' favour before the final run: pullback buys on a breakout days later, so its twins now
start the morning after that fill (their earlier start had caught the rise that triggered it).

| | Trades | Signal | Random other stock, same day | Difference | t (weeks) | Recent | Verdict |
|---|---|---|---|---|---|---|---|
| Stocks pullback | 22,377 | +0.075 R | +0.102 R | −0.027 | −3.7 | −0.017 | **off** |
| Stocks momentum burst | 14,106 | +0.079 R | +0.099 R | −0.020 | −2.2 | −0.017 | **off** |
| Crypto 52-week high | 323 | +0.594 R | +0.337 R | +0.257 | 0.8 | −0.054 | **off** |
| Crypto momentum burst | 4,883 | +0.309 R | +0.195 R | +0.115 | 0.7 | +0.029 | **off** |

In the unseen years 2008–2016 the stock signals lose to chance too (−0.029 and −0.011). They made money because the market
rose, and any stock bought that day did better on average. With the signals off, their share goes to the Core book:
**Core 90%, fast crypto trend 10%.**

## Round 4: what could take their place (written before any run)
**Stock factors.** Data: every US stock from 2007-04 to 2026-03, dead ones included, raw prices with splits repaired, no
dividends (the comparison has none either). List: each month end the 500 stocks with the highest median 50-day dollar
volume, price ≥ $5, a full year of history, ordinary stocks only (funds are recognised by a daily move that follows
another fund or index too closely, or by a known list of fund tickers). A stock with a daily move above +100% or below
−60% in the look-back is left out (possible data error; uses the past only).
Each holds the best 50 in equal parts, re-chosen monthly, traded at the next close, 0.10% a side; it is compared with all
500 in equal parts, same trading rules.
- S1 momentum: return over 12 months without the last. S2 smooth momentum: the same ÷ its volatility.
- S3 low volatility: lowest 12-month daily volatility. S4 nearness to the 52-week high.
- S5 reversal: worst last month among stocks with positive 12-month momentum. S6 S2 and S3 ranks averaged.

Passes if: the return above the 500 has t ≥ 3 over the whole test, is positive in both parts at ×1 and ×2 costs; and the
whole account (20% of it from the Core book) passes the amended variant rule on excess Sharpe. Six trials → 100.

**L1, more risk on what works.** The whole new account (Core 90, crypto trend 10) at 1.5×, borrowing at T-bills + 1.5% a
year, reset monthly. It earns no better Sharpe by construction; it is a choice of risk. It may become the "Bold" profile
(never the default) only if it returns more than SPY in both periods with a shallower worst drop, at ×1 and ×2 costs.
Trial 101.

## Results 8: round 4, and what the app becomes (20:05 UTC)
**Stock factors: all six fail** (2008-05 → 2026-03, 498 stocks on average, dead ones included; return above the same 500
in equal parts):

| | t | Older, a year | Recent, a year | Worst drop |
|---|---|---|---|---|
| S1 momentum | +1.26 | +2.4% | +28.3% | −69.4% |
| S2 smooth momentum | +0.81 | +0.4% | +22.0% | −68.0% |
| S3 low volatility | −0.51 | −1.6% | −3.0% | −34.5% |
| S4 near the 52-week high | −0.68 | −2.7% | +1.5% | −48.4% |
| S5 reversal in winners | −1.42 | −5.3% | −2.7% | −66.4% |
| S6 smooth + calm | −0.52 | −1.9% | +0.3% | −42.3% |

**L1 (1.5× with borrowed money) fails:** +16.9% / +17.6% a year at normal costs, but at double costs recently 16.4%
against SPY's 17.4%; worst drop −31.5%.

**Signals by quality** (looked at so that the verdict on raw signals is fair to the app, which only buys good scores): no
quality band beats chance reliably in any of the four; the best is t +1.7 (crypto burst, middle third), the crypto burst's
top 10% is at −2.5.

**The account that is left** — Core book 90%, fast crypto trend 10%, 2017-12-29 → 2026-12 (Sharpe above T-bills):

| | Older | Recent | A year | Recent, a year | Worst drop |
|---|---|---|---|---|---|
| **New account** | **0.90** | **0.85** | **+13.1%** | +13.9% | **−21.3%** |
| at double costs | 0.84 | 0.79 | +12.2% | +13.1% | −22.0% |
| Core book alone (100%) | 0.56 | 0.70 | +8.5% | +11.4% | −17.0% |
| SPY | 0.57 | 0.81 | +13.7% | +17.4% | −33.7% |

**Read this before trusting it:** the lead over SPY in Sharpe comes entirely from the tenth in Bitcoin and Ethereum;
without it the account has SPY's Sharpe at half its risk and earns less. It earns less than SPY since 2023 either way.
Coins rose far more in 2020–21 than they may ever again. BTC and ETH were the two most traded coins on 80–100% of the
days of every year, so the choice itself is not hindsight; that crypto survived is.

### How "switched off" is built
The signal strategies keep scanning and keep their live record, but get **no money**: a new switch per strategy, "Put money
on it", off by default. A live scoreboard compares every closed signal with random stocks bought the same day. If a
strategy beats chance with t ≥ 2 over at least 100 closed live signals, the app says so; the switch stays the user's.

## Round 5: who is forced to trade? (written 20:33 UTC, before any run)
The first four rounds looked for patterns in prices. This one looks for people who must trade whatever the price, because
that is the one kind of edge with a reason to last. Read first, and not tested: the industry trend strategy of Zarattini &
Antonacci (2024), because on real ETFs the paper itself reports a Sharpe of 0.61 against SPY's 0.59; front-running
leveraged ETFs at the close (needs minute data of thousands of stocks; reported before costs only).

- **M1, front-running the rebalancers** (Harvey, Mazzoleni & Melone, "The Unintended Consequences of Rebalancing", NBER
  33554, version of 2025-12). Pension and balanced funds keep about 60% stocks / 40% bonds. After stocks beat bonds they
  must sell stocks and buy bonds, on known days. The paper's rule, unchanged: simulate 60/40 funds in SPY / IEF.
  *Threshold* = the average drift from 60% over funds that rebalance at 0, 0.1, … 2.5 points of drift. *Calendar* = the
  drift of a fund that rebalances on the last trading day of the month. Position each close, held for one day, long SPY
  and short IEF (or the reverse): the average of −Threshold ÷ 1.5% and of the calendar part, which is −sign(Calendar) in
  the last five trading days, +sign(Calendar four trading days before month end) on the first day of a new month, else 0.
  Capped at ±1 here. Money not used earns T-bills. Costs 0.01% per side on each leg, 0.3% a year to borrow the short leg.
  The paper's data end on 2023-03-17: everything after is unseen.
- **V1, the fear premium** (Simon & Campasano 2014; Avellaneda & Papanicolaou 2019). Insurance against crashes is sold
  above its fair price. Short VIX futures at half size (−0.5× the daily return of VIXY; it includes the crash of
  2018-02-05) while VIX closed below VIX3M, else T-bills. Costs 0.05% per side.
- **U1, turn of the month** (Lakonishok & Smidt 1988; McConnell & Xu 2008). SPY on the last trading day and the first
  three of the next month, else T-bills. Costs 0.01% per side. Everything after 2008 is unseen by the paper.

**Rule 1** as before (excess Sharpe ≥ 0.5 older and recent, ≥ 0.3 in both at ×2 costs, t ≥ 3), and Sharpe ≥ 0.5 after the
paper's own sample.

**Extra checks for whatever passes; they can only take the pass away:**
1. Without its ten best days: Sharpe ≥ 0.3.
2. Nearby settings: at least 3 of 4 keep ≥ 0.5 in both periods (M1: TLT for IEF; last 4 days; drift 0–2 points; a
   70/30 fund. V1: −0.25×; VIX below 0.95 × VIX3M; one day later; VIX below 20. U1: days −1…+2, −2…+3, −1…+4, QQQ).
3. Timing you can really trade: the signal computed from prices at 15:45 New York and filled at the close (minute data)
   keeps ≥ 80% of the Sharpe. The next open is reported too: if that works as well, no live engine is needed.

**Rule 2, the whole account** (Core 90 / crypto trend 10; there are no signal orders to shuffle any more). Two ways to use
M1: *O1*, on top of the account at up to 50% of it, long and short (needs a margin account); *O2*, no borrowing and no
shorts: the account's own SPY and IEF weights are shifted by half the M1 position, never below zero and never above
100% in total, T-bills absorb the rest. V1 or U1 would take 10% / 20% from the Core book. Adopted if the excess Sharpe is
higher in both periods at ×1 and ×2 costs, the worst drop at most 1 point deeper, and in 2,000 block bootstraps the new
account has the higher Sharpe in at least 90%. If O1 and O2 both pass, O2 wins: it needs no margin.
Trials: 101 + M1, V1, U1, O1, O2 = **106**.

## Results 9: round 5 (20:34 UTC; Sharpe above T-bills)
| | From | Older | Recent | t | After the paper | A year (recent) | Worst drop | Rule 1 |
|---|---|---|---|---|---|---|---|---|
| M1 rebalancing flows | 2002 | 0.84 | **0.24** | **3.8** | 0.38 | +8.2% (+5.5%) | −11.9% | fail (recent) |
| V1 fear premium | 2011 | 0.81 | **0.06** | 2.7 | 0.52 | +18.4% (+1.6%) | −36.4% | fail |
| U1 turn of the month | 1993 | 0.37 | 0.36 | 2.2 | 0.39 | +5.2% (+6.5%) | −18.0% | fail |
| SPY | 2002 | 0.53 | 0.80 | 2.7 | | +10.9% (+17.2%) | −55.2% | |

M1 is the first candidate whose published result could be reproduced here from scratch on other instruments. Its long
record is real (t 3.8, no stock-market exposure); since 2023 it has made less than half of that. By the rule: not adopted.
The account tests O1 and O2 are therefore not run.

## Round 6: all of them instead of the best of them (written 20:35 UTC, before any run)
Every candidate so far was judged alone, and three years are too short to judge one: a true Sharpe of 0.8 shows less than
0.3 over three years about one time in five. Choosing the one that did well recently is how people fool themselves;
holding *all* that were good before, without looking at the recent years, is not.

- **Who is in is decided by the older years only:** every candidate of rounds 1–5 with an excess Sharpe ≥ 0.5 and t ≥ 2
  before 2023-12-23 at normal costs, that a small US broker account can trade. In: **C2** (BTC/ETH ensemble, 1.35),
  **I2** (QQQ intraday, its unseen first years 2007–2011 included), **M1** (0.84), **V1** (0.81). Out: F1 (perpetual
  futures), C1 (twenty coins, most not at such a broker; the same idea as C2), everything below 0.5.
- **The bundle B:** each member gets a share of the bundle by 1 ÷ its volatility of the last 126 trading days, set at each
  month's first close and used from the next day; the shares add up to 100% (no borrowing). A member that has no history
  yet gets nothing. 0.02% of every amount moved between them.
- **B20 / B40:** 20% / 40% of the account go from the Core book to the bundle, set back monthly.
- **Judged by Rule 2 as written in round 5** (excess Sharpe higher in both periods at ×1 and ×2 costs, worst drop at most
  1 point deeper, ≥ 90% of 2,000 block bootstraps), until 2026-03, where the minute data end. If both pass, the higher
  older Sharpe wins.
- **What I already know and must say:** I have seen each member's recent result, so this is not a blind test; the only
  protection is that the choice uses the older years alone. So passing does not put money on it: it is built, traded on
  Alpaca paper or tracked in the app, and compared with this backtest. Only live months can finish the proof.
Trials: 104 (O1 and O2 not run) + 2 = **106**.

## Results 10: round 6 (20:36 UTC, 2018-01 → 2026-03, Sharpe above T-bills)
| | Older | Recent | A year (recent) | Worst drop | ×2 costs | Bootstrap |
|---|---|---|---|---|---|---|
| Account today (Core 90, crypto trend 10) | 0.90 | 1.06 | +13.8% (+16.8%) | −21.3% | 0.84 / 1.01 | |
| B20 | 1.12 | 1.10 | +14.7% (+15.9%) | −17.1% | 1.03 / 1.02 | 100% / 100% |
| **B40** | **1.35** | **1.13** | **+15.7%** (+15.0%) | **−13.3%** | 1.24 / 1.02 | 100% / 100% |
| The bundle alone | 2.07 | 1.05 | +13.1% (+10.1%) | −3.7% | 1.83 / 0.78 | |
| The bundle since 2007 | 1.49 | 1.05 | +10.3% (+10.1%) | −10.5% | 1.25 / 0.78 | |
| SPY | 0.57 | 0.75 | +13.2% (+16.5%) | −33.7% | | |

Both pass; B40 has the higher older Sharpe. The members hardly move together (I2 and M1: −0.04 to 0.04 with everything).
In plain return the recent years are a little *lower* than today's account; what improves is the ride.

### Trying to break it (written before running; each can only take the pass away)
1. **Leave one out:** without any one member, the account with the bundle at 40% still has a higher excess Sharpe than
   today's account in the older part, and at most 0.10 less in the recent part.
2. **Nearby settings:** volatility over 63 and 252 days, equal shares: same condition as 1.
3. **Triple costs:** the account keeps an excess Sharpe above SPY's in both parts.
4. **Its ten best days removed**, the bundle alone keeps ≥ 0.5 over all years and ≥ 0.3 recently.
5. **Timing of M1:** signal from prices at 15:45 New York, filled at the close: ≥ 80% of the Sharpe of the close-to-close
   version on the same days (SPY and TLT minutes, 2007 → 2026-03; there are no
   IEF minutes in the files, so TLT stands in for it on both sides of the comparison).
6. **Cash that earns nothing:** I2 and M1 are paid on top of T-bill interest, which needs a margin account (the cash stays
   in BIL, the trades use buying power). Without that interest the account must still be higher in the older part and at
   most 0.10 lower in the recent part. If only this fails, the app says that a margin account is required.

## Results 11: five of six attacks survived, so the bundle is not adopted (20:42 UTC)
Account with the bundle at 40%, Sharpe above T-bills older / recent (today's account: 0.90 / 1.06):

| Check | Result | |
|---|---|---|
| 1 Leave one out | 1.23–1.39 / 0.98–1.19 | pass |
| 2 Volatility over 63 / 252 days | 1.31 / 1.18, 1.36 / 1.08 | ok |
| **2 Equal shares** | 1.25 / **0.89** (needed 0.96) | **fail** |
| 3 Triple costs | 1.13 / 0.90 (SPY 0.57 / 0.75) | pass |
| 4 Ten best days removed (bundle alone) | 1.33 / 0.85 | pass |
| 5 M1 decided at 15:45 | 0.81 against 0.85 | pass |
| 6 No interest on the cash of I2 and M1 | 1.30 / 0.98 | pass |

Equal shares give the crash insurance (V1, four times as jumpy as the others) far too much weight, so the failure has an
explanation. Explanations after the fact are cheap; the rule was fixed first and the bundle gets **no money**.

## The live trial (fixed 20:42 UTC, before its first trade)
It is still the best thing found today, and the only proof left is one nobody can fit: the future. So the app trades it
**live on paper**, at real prices, at the minutes the rules ask for, and shows every trade:
- **Members and rules exactly as tested:** I2 every half hour 10:00–15:30 New York, flat before the close; M1 and V1 ten
  minutes before the close (V1 through SVXY, which *is* −0.5× the VIX futures since 2018); C2 after the UTC day ends.
- Fills at the live price of that moment plus the tested costs. A decision missed (app off, no price) is not filled in
  later: the position simply stays as it was, and the day is marked.
- Starting shares: those of the backtest's last month. From 126 live days on, the members' own live volatility.
- **Judged after 12 months, not before:** the trial may be offered as a real part of the account only if its live excess
  Sharpe is ≥ 0.5 **and** higher than the Core book's over the same days, with a worst drop under 15%. Until then the
  page says "on trial: no money".

## Round 7: the months nobody has looked at (written 21:12 UTC, before any run)
Every test of I2 and of the bundle stopped in March 2026, where the minute archive ends. April to December 2026 is unseen
for both (M1, V1 and C2 were seen up to December within "recent", so only I2 is truly blind). Method, fixed now:
- QQQ in half-hour bars from another source. Prices at the half hours are exact; only the average price of the day (VWAP) is
  approximated from half-hour bars. First the same shortcut is applied to 2018-01 → 2026-03 and must match the minute
  version (correlation of daily returns ≥ 0.95); otherwise the unseen months are not reported at all.
- Same rules, same costs (0.005% a side), then ×2. The bundle uses the shares from its own volatility rule, carried on.
- **What it can change:** nothing is adopted on nine months. If I2 loses more than 5% in the unseen months, or the bundle
  loses money, the Trial page must say so next to the backtest; if they do well, the page says that too, with the number of days.

## Results 12: the unseen months (21:13 UTC)
The shortcut is good enough: correlation with the minute version 0.987 over 2018 → 2026-03 (Sharpe 1.50 against 1.41, so it
flatters a little). Half-hour bars from Twelve Data; coins end in November, so the bundle does too.

| 2026-04 → 2026-11, 168 days | Return | Sharpe above T-bills | Worst drop | ×2 costs |
|---|---|---|---|---|
| **I2, blind** | +8.9% | **1.21** | −2.4% | +7.4%, 0.93 |
| I2 to 2026-12-23, 185 days | +11.3% | 1.50 | −2.4% | +9.7%, 1.24 |
| **Bundle** | +3.8% | **0.47** | −3.1% | +2.8%, 0.13 |
| M1 / V1 / C2 (seen before) | −0.5% / +6.0% / +2.6% | −0.78 / 0.33 / 0.07 | −4.3% / −23.3% / −4.9% | |
| SPY | +13.3% | 1.03 | −11.5% | |

- I2 kept working where nobody could have tuned it. Eight months are still little: a Sharpe of 1.2 over that time is about one
  standard error above zero. It also failed on 2007 → 2011 (results 5), so it stays on trial.
- The bundle earned less than its backtest (0.47 against 1.05), as warned. The rebalancing flows lost money. **The decision not
  to adopt the bundle looks right.** The Trial page shows these numbers next to the backtest.
- I2's edge is thin per trade and depends on the price really paid. That can be measured: the trial can send I2's trades to an
  Alpaca **paper** account (off by default) and compare each fill with the price it decided on.

## Round 8: is intraday momentum one lucky ticker, or how markets work? (written 21:16 UTC, before any run)
Dealers who sold options and leveraged funds must buy after a rise and sell after a fall, most of all before the close
(Baltussen, Da, Lammers & Martens, J. Financial Economics 2021, 60 futures, 1974–2020). If that is the cause, it should show
up in many markets. Ten ETFs with minute bars, 2007-04 → 2026-03: SPY, QQQ, DIA, IWM, SMH, XLE, EEM, TLT, GLD, USO (all there
are, none left out; SPY, QQQ, IWM, DIA and SMH alone were seen before, so I3 is only half blind).
- **I3:** the I2 rule on all ten, a tenth of the capital each.
- **I4, last half hour:** at 15:30 New York, long if the ETF is above yesterday's close, short if below; out at the close. A tenth each.
- **I5:** I4 only on days the move so far is bigger than its average over the last 14 days (hedgers have more to do).
Costs per side: 0.5 bp SPY, QQQ, IWM, DIA, TLT, GLD; 1 bp SMH, XLE, USO; 1.5 bp EEM; then ×2.
**Pass:** Rule 1, and at least 7 of the 10 markets above zero after costs on their own. A pass is not adopted: it joins the
trial's waiting list and is checked on the unseen months. Trials go from 106 to 109.

## Results 13: ten markets (21:18 UTC): all three fail
| | Older / recent | t | ×2 costs | Markets above zero alone | |
|---|---|---|---|---|---|
| I3 the I2 rule on ten ETFs | 0.65 / −0.38 | 2.3 | −0.12 / −1.18 | 9 of 10 | fail |
| I4 last half hour | 0.34 / −4.08 | 0.1 | −0.68 / −5.93 | 5 of 10 | fail |
| I5 last half hour, big days | 0.69 / −2.57 | 2.0 | 0.10 / −3.61 | 8 of 10 | fail |

- Before costs the effect is real in all three (Sharpe 1.1 to 1.3): how markets work, not one lucky ticker. But it is 1 or 2
  basis points a day and costs eat it. Only SPY and QQQ move enough for their spread, and only QQQ still does.
- **The last half hour has turned.** From 2024 to 2026 it went *against* the day in SPY, QQQ, IWM, DIA, SMH, XLE and USO
  (−1 to −14 bp a day), after 15 years with it. It was checked for data errors (all minutes present, same picture in every
  market). Betting on the reversal now would be a rule made from its own result, so it is not tested here.
- What it means for I2: its edge comes from earlier in the day, and it can fade the same way. The trial is the place to see that.

## Round 9: the Core book for someone who can't buy US funds (written 21:50 UTC, before the replay)
Brokers in the EU and the UK don't sell US-listed ETFs to retail clients (no KID document, PRIIPs rules). For such an account
the list "Trades to place" can't be bought as written. This is not a new strategy, so it adds no trial: the signals stay those of
the US funds, only what is bought changes.
- **Funds, chosen by what they hold, a US dollar line in London and how much they trade, not by their return:** SPY → CSPX,
  EFA → EXUS, EEM → EIMI, IEF → CBU0, TLT → DTLA, GLD → IGLN, DBC → ICOM, VNQ → IDUP, BIL → IB01.
- **Seen before this was written:** each fund's own tracking (monthly correlation 0.88 to 0.99; ICOM −2.2 points a year next to DBC, IDUP
  −1.1, the others within 1). **Not seen:** the book's result with them.
- **Replay:** 2019-03 → 2026-12, decisions from the US closes, traded at the next London close, 0.10% a side (0.03% for T-bills). EXUS
  begins in 2024; EFA stands in for it before.
- **Offered as a setting without a warning if** the book earns at most 1 point a year less than with the US funds and its worst drop is at
  most 3 points deeper. Otherwise it is offered with the measured gap written next to it: it is still the only version such an account can buy.

## Results 14: the Core book in European funds (21:51 UTC): offered without a warning
| 2019-03 → 2026-12 | A year | Worst drop | Sharpe above T-bills |
|---|---|---|---|
| US funds, 0.05% a side | +10.75% | −16.6% | 0.80 |
| US funds, 0.10% a side | +10.46% | −17.0% | 0.78 |
| **European funds, 0.10% a side** | **+10.20%** | −17.0% | 0.78 |

- 0.55 points a year less, half of it from the higher cost assumed, with a worst drop 0.4 points deeper: inside both limits.
- **Two departures from the plan above.** VUAA replaces CSPX (same index, more trading, $142 a share instead of $793, which matters without
  fractional shares); with CSPX the result was +10.16%. The cost of trading the T-bill fund wasn't charged on either side; at 0.03% it is
  at most 0.2 points a year, which still passes.
- Setting `account.funds` (Admin → Settings → Trade plan). Prices are kept apart from the US stocks. A change takes effect at the next weekly check.
  Reproduce with `scripts/european_funds_lab.py`.

## Round 10: the Core book before 2007 (written 21:56 UTC, before any run)
The Core book would hold 90% of the money and has never been tested on prices from before the ETFs it trades. Funds on the same markets
go back further, so the same code, unchanged, runs on twenty more years: the crash of 1987, the bond crash of 1994, 1998, 2000–2002.

- **Stand-ins** (Yahoo, with distributions): SPY = VFINX; EFA = VWIGX from 1988 (a distribution is missing in 1987), then VGTSX from
  1996-05; EEM = VEIEX (1994); TLT = VUSTX (1986); IEF = VFITX (1991); VNQ = FRESX, then VGSIX from 1996-06; GLD = gold future (2000-09);
  DBC = S&P GSCI spot index (no roll yield or interest, so only roughly what a fund would have earned); T-bills = the 13-week rate (^IRX).
  No coins. I looked at these funds' yearly returns to check the data, not at any result of the book.
- **Period:** from the first day with a year of prices for stocks and long bonds (about 1987-05) to 2007-05-31, the day before the old test starts.
  Also split at 1997-12-31. A market joins when it has a year of prices. 0.05% a side; again at 0.10%.
- **Compared with** VFINX, and with the plainest rival there is: **60% stocks, 40% medium/long bonds, set back once a year** (VUSTX until VFITX
  has a year of prices), same costs. The rival is also run on the known years 2007-06 → 2026-12 (SPY / IEF), which no spec here has done.
- **Rule (Sharpe above T-bills).** The Core book keeps the label "supported" only if, over 1987–2007, it is ≥ 0.4, at most 0.1 below the *better* of the two
  rivals, and its worst drop is at most half of VFINX's. If it fails, the label goes, and the app's pages and README say which plain portfolio did as
  well or better. The money split is not changed by this round either way (nothing was tested to take its place), but the result is the first thing
  the README says about it. No new trial: nothing is chosen.

## Results 15: the Core book on 1987–2007 (21:57 UTC): passes
| After costs | A year | Sharpe above T-bills | Worst drop | t |
|---|---|---|---|---|
| **1987-05 → 2007-05, never seen: Core book** | +10.2% | **0.71** | **−16.7%** | 3.2 |
| 60/40 | +9.9% | 0.52 | −23.8% | 2.3 |
| Stocks | +11.1% | 0.44 | −47.5% | 2.0 |
| 2007-06 → 2026-12, no coins: Core book | +6.8% | 0.62 | −15.7% | 2.7 |
| 60/40 | +8.0% | 0.64 | −30.0% | 2.8 |
| Stocks | +10.3% | 0.52 | −55.2% | 2.3 |
| *since 2018 only:* Core book / 60/40 / stocks | +6.9 / +8.7 / +13.7% | 0.48 / **0.58** / 0.64 | −15.7 / −21.3 / −33.7% | |
| **All 40 years: Core book** | +8.5% | **0.66** | **−16.7%** | **4.2** |
| 60/40 | +8.9% | 0.58 | −30.0% | 3.7 |
| Stocks | +10.7% | 0.48 | −55.2% | 3.1 |

- All three conditions hold (0.71 ≥ 0.4; better than both rivals; worst drop a third of the stocks'), at double costs too (0.68). The rules and settings
  were fixed on other years, so this is the strongest evidence in this document.
- **Not an effect of slow fund prices** (checked after the result, it could only weaken it): traded one day later 0.75, five days later 0.77, without foreign
  markets 0.72, without commodities 0.75.
- **What it is worth:** over 40 years the book earned about what 60/40 earned (a little less) with half the worst drop. Its lead comes from the bad years
  (1998–2007: 0.83 against 0.35). In good years for stocks it lags, and **since 2018 a plain 60/40 beat it** in return and Sharpe. Whoever holds it must
  accept years like that.
- The stand-ins could not be traded daily for free at the time; this tests the rule, not what someone would have earned then.
  Reproduce with `scripts/corebook_history_lab.py`.

## Round 11: is the Bitcoin/Ethereum trend more than luck? (written 22:01 UTC, before any run)
The account's lead over SPY in Sharpe rests on this tenth of the money, tested on two coins from 2017-08 on. Two looks at data it never used, same rule: held
while the 28-day return at the week's last close is above zero, traded at the next close, else T-bills.
- **A, Bitcoin before the test:** Bitstamp's daily closes, 2012-01-01 (before that hardly anything traded) → 2017-08-31. Cost 0.5% a side (fees were higher
  then); 0.2% also shown. Passes if its Sharpe above T-bills beats holding Bitcoin and its worst drop is smaller.
- **B, every other coin:** the archive's coins, dead ones included, without BTC and ETH. Each day the 50 with the highest median 30-day volume (listed ≥ 90 days),
  equal parts, set weekly: once always held, once each coin only while its own 28-day return is positive (its part in T-bills otherwise). 0.2% a side.
  Passes if the timed version has the higher Sharpe above T-bills both before and after 2023-12-23, and a smaller worst drop.
- **What follows.** Both pass: it stays, and the page says it was checked on other data. One passes: it stays at 10%, and the page says which one failed.
  Both fail: it is switched off by default and its tenth goes to the Core book. No new trial: nothing is chosen.

## Results 16: the coin trend on data it never used (22:02 UTC): both pass
| | A year | Sharpe above T-bills | Older / recent | Worst drop |
|---|---|---|---|---|
| **A** Bitcoin 2012-01 → 2017-08, trend, 0.5% a side | +219% | **1.91** | | −70.3% |
| held | +240% | 1.82 | | −84.9% |
| **B** 388 other coins 2019-05 → 2026-11, trend | +31.0% | **0.74** | **1.17 / −0.14** | **−57.4%** |
| held | −18.5% | 0.18 | 0.56 / −0.52 | −97.7% |
| B at 0.4% a side: trend / held | +27.1 / −20.1% | 0.68 / 0.16 | 1.12 / −0.21, 0.54 / −0.55 | −60.0 / −98.0% |

- **The rule is not luck:** stepping aside when the last 28 days are down helped on Bitcoin's early years (a little) and on 388 other coins (a lot).
- **What stays uncertain is the coins, not the rule.** In the last three years the timed basket of other coins still lost to T-bills, just far less than the
  coins themselves. The tenth in Bitcoin and Ethereum pays only while those two keep rising over the years. It stays at 10%.
- Reproduce with `scripts/coin_trend_lab.py`.

## Round 12: more markets, and was Friday lucky? (written 22:23 UTC, before any run)
Trend following over a century works better the more markets it holds (Hurst, Ooi & Pedersen 2017). The Core book's trend part follows eight, without coins.
- **W1, a wider trend part:** the same rules, unchanged, on the eight plus company bonds (LQD), high-yield bonds (HYG), inflation bonds (TIP), Europe (VGK),
  Japan (EWJ), silver (SLV), farm goods (DBA), industrial metals (DBB), the dollar (UUP) and the yen (FXY). A fund joins with a year of prices. These ten were
  picked by kind of market, once, without looking at any result.
- **Data:** the ETFs from 2007-06; before that, on 1987–2007, only the ones that have an old fund: VWESX for LQD, VWEHX for HYG, VIPSX (2000) for TIP, VEURX (1990)
  for Europe and VPACX (1990) for Japan. Costs 0.05% a side, and 0.10%.
- **Adopted only if** its Sharpe above T-bills is higher than the current book's in **all three** periods (1987–2007, 2007–2017, 2018–2026) at both costs, with a worst drop at
  most 1 point deeper in each. Eighteen funds are a burden for a small account, so a gain under 0.05 over the 40 years counts as none. Trials 109 → 110.
- **T1, the day of the check** (information, nothing is chosen): the current book decided on each of the five days of the week. If the last day of the week beats the average of the five
  by more than 0.10 in Sharpe over 40 years, every number shown for the book is too good and gets replaced by that average.

## Results 17: round 12: W1 fails, and Friday was not lucky
| Sharpe above T-bills (worst drop), 0.05% a side | Today's book | W1, eighteen funds |
|---|---|---|
| 1987–2007 | 0.71 (−16.7%) | 0.76 (−17.5%) |
| 2007–2017 | **0.75** (−11.8%) | 0.62 (−12.1%) |
| 2018–2026 | **0.47** (−15.7%) | 0.43 (−14.4%) |

- **W1 is not adopted:** better on the old years, worse on both newer ones, the same at double costs. Most of what was added are bonds and slow currencies:
  they take room from stocks and gold without adding calm the book lacked.
- **T1:** decided on Monday to Friday, 40 years: 0.71, 0.72, 0.70, 0.68, **0.66**. The app's day (the last of the week) is the worst of the five, so its numbers are
  not flattered. The differences are noise; moving to Tuesday because it came out first would be fitting, so the day stays.
- Reproduce with `scripts/corebook_wider_lab.py`. Trials: 110.

## Round 13: fewer orders (written 22:33 UTC, before any run of the variants)
**What was missed until now.** Every test charges a percentage per trade. Real brokers also have a minimum fee per order. Counted on 2018–2026, the Core book asks for about
204 fund orders and up to 49 T-bill orders a year, in 49 of 52 weeks. At $1 an order that is 2.8% a year of a $10,000 account, at $4 it is 11%: more than the book earns above T-bills. The README's
"most weeks there is little or nothing to do" is wrong.

- **Variants** (nothing else changes): the band under which a weight change is not traded at **5%, 7.5% or 10%** of the book instead of 2.5% (exits always happen); **a check once a
  month** instead of once a week (the last trading day), with the 2.5% and with the 5% band. Five variants: trials 110 → 115.
- **Pass:** percentage costs only (0.05% a side), Sharpe above T-bills at most 0.03 below today's in **each** of 1987–2007, 2007–2017 and 2018–2026, worst drop at most 1.5 points deeper in each, and at
  most **half** the orders.
- **Of those that pass, the one with the fewest orders becomes the default.** It may be slightly worse on paper; it is better in a real account. If none passes, nothing changes except that the
  page and README tell which fee makes the book pointless for which account size.
- Reported for the winner and for today: what is left at $1 and $3 an order for accounts of $5,000, $10,000 and $50,000.

## Results 13b: round 13: no variant passes, the default stays, and three mistakes of ours came to light
| A year, Sharpe above T-bills, worst drop, orders a year | 1987–2007 | 2007–2017 | 2018–2026 | |
|---|---|---|---|---|
| **Today: weekly, 2.5%** | +10.2%, 0.708, −16.9%, 163 | +6.8%, 0.746, −11.9%, 212 | +6.9%, 0.482, −15.2%, 213 | |
| Weekly, 5% | +10.4%, 0.741, −16.4%, 91 | +6.5%, 0.730, −12.4%, 108 | +6.8%, 0.477, −15.3%, 125 | fails (not half the orders) |
| Weekly, 7.5% | +10.1%, 0.700, −18.1%, 60 | +6.3%, 0.712, −11.6%, 81 | +6.6%, 0.456, −16.3%, 94 | fails (by 0.004 in 2007–2017) |
| Weekly, 10% | +9.3%, 0.611, −18.6%, 51 | +6.4%, 0.747, −13.5%, 68 | +6.8%, 0.474, −15.7%, 72 | fails |
| Monthly, 2.5% | +10.8%, 0.765, −16.0%, 56 | +7.1%, 0.760, −15.1%, 66 | +6.9%, 0.467, −14.4%, 76 | fails (drop in 2007–2017) |
| Monthly, 5% | +10.5%, 0.736, −16.0%, 35 | +6.4%, 0.688, −14.2%, 44 | +7.0%, 0.476, −14.9%, 55 | fails |

(With the corrected simulator, see below. All five failed with the first one as well, the closest by 0.004.)

- **By the rule nothing changes.** The rule did not count minimum fees, and that is where the difference is: 2018–2026, $10,000 at $3 an order, **−0.3%** a year today and **+4.7%** at
  the 10% band; $5,000 at $3, −19.8% and +2.3%; $50,000 at $1, +6.5% and +6.7%. Which one is right depends on the reader's broker, so it is a setting
  (`strategies.core_book.band_pct`), and Today says what the entered fee costs a year and what 10% would save.
- **Mistake 1, the order list.** The band was also applied to T-bills. A buy could be listed without the T-bill sale that pays for it, and T-bills could be bought with money other funds had
  already grown into. Replayed week by week over 2018–2026 the list borrowed up to 9% of the book (28% with a 10% band). T-bills are now always what is left; the same replay stays within 0.5%.
- **Mistake 2, the simulator corrected drift every day**; the app checks once a week. Without coins this changes nothing, with coins it flattered the book (2018–2026: +8.45% a year became +8.04%).
- **Mistake 3, the simulator skipped new positions smaller than the band**; the app buys them. `corebook.simulate` now does both as the app does. Redone with it:

| | Before | Now |
|---|---|---|
| Whole account, a year (last 3 years) | +13.0% (+14.0%) | **+12.6% (+14.2%)** |
| Sharpe above T-bills, older / recent (SPY 0.58 / 0.84) | 0.91 / 0.89 | **0.86 / 0.90** |
| Worst drop | −21.3% | −21.5% |
| Costs ×2, ×3 | +12.2%, +11.4% | +11.7%, +10.9% |
| Nearby settings that still beat SPY | 8 of 9 | 8 of 9 |
| Deflated Sharpe | 0.75 (110 trials) | 0.71 (115 trials) |
| US funds at 0.05% a side, European ones at 0.1% (2019-03 on) | +10.75%, +10.20% | +10.61%, +10.10% |

- **The check that was missing:** `scripts/order_list_replay.py` sends the Core book and the coins through the code behind "Trades to place", from one pot of money:
  **+12.4% a year (+14.3% in the last 3 years), worst drop −21.6%**, 230 orders a year. With $1 per fund order on $10,000 +10.9%, with $3 +7.4%, and +9.9% at $3 with the 10% band.
  The test and the app now agree. The account borrows for a day or two when coins are bought at the weekend and funds can only be sold on Monday: at most 2%.
- **The trend part no longer meets rule 1 of the Core book's design** (Sharpe above 0.30 in every period): 0.27 in 2018–2023, was 0.36. It stays, against the letter of that rule, for one reason:
  the whole book was tested later on twenty years nobody had looked at and passed (Results 15, unchanged by this). Whoever weighs this differently should trust the book less.
- Verdicts of earlier rounds that compared something with the Core book used the old simulator on both sides and were not redone, except W1 (still fails: 0.630 against 0.746 and
  0.427 against 0.482) and T1, where Friday is now second of five (0.65 to 0.66 on every day), not the worst.
- Reproduce with `scripts/corebook_orders_lab.py`, `scripts/account_lab.py`, `scripts/corebook_lab.py` and `scripts/corebook_wider_lab.py`. Trials: 115.

## The live trial trades as tested (00:31 UTC, 24 December)
After the mistakes of round 13 the same question for the trial: does the app do what the labs did? `scripts/trial_replay.py` feeds past prices to the app's own `Trial` class, day by day.

| | Lab: a year, Sharpe above T-bills | App code | Correlation of days |
|---|---|---|---|
| Nasdaq intraday, 2024-01 to 2026-03 (before T-bill interest) | +7.8%, 0.95 | +7.9%, 0.96 | 0.997 |
| Fund rebalancing, 2023-12 to 2026-11 | +4.7%, 0.08 | +4.6%, 0.07 | 0.999 |
| Calm markets (lab: half a short in VIXY, app: SVXY) | +0.4%, 0.02 | +3.2%, 0.11 | 0.997 |
| Bitcoin and Ethereum trend | +8.4%, 0.37 | +8.4%, 0.37 | 1.000 |

- **It does.** The Nasdaq days that differ are around holes in the minute data.
- One flaw found: a past session without its first prices stopped the Nasdaq strategy for the next 14 sessions. It is now left out of the average (at least 10 sessions must be there).
- **What it also shows:** since the end of 2023 fund rebalancing and calm markets earned about what T-bills pay. The bundle's recent profit is the Nasdaq strategy's, with some help from the coins.
  The page says so. The rule for the verdict in December 2027 stays as written.

## Round 14: half rule, half market (written 00:37 UTC, 24 December, before any run)
**Why.** The Core book steps aside in bad years and lags in good ones; plain 60/40 does the opposite. Two ways to be wrong at different times are usually better held together
than chosen between. **Known beforehand:** I have seen what each half did in every period, so this is not a test on unseen data; only the mix is new.

- **A1:** half the Core book's weights as today, half 60% SPY / 40% IEF (long bonds before IEF existed). **A2:** half the Core book, half SPY. Same weekly check, same 2.5% band, same
  simulator. Trials 115 → 117.
- Periods: 1987–2007, 2007–2017, 2018–2026, at 0.05% and 0.10% a side, without coins; then the whole account (90% in the mix, 10% in the coin rule), 2017-12 on, older and recent.
- **Rule D, becomes the default:** Sharpe above T-bills higher than today's in each of the three periods at both costs, and a worst drop at most 1.5 points deeper in each; and the same in the
  whole account, older and recent. If both pass, the one with the higher Sharpe in its worst period.
- **Rule O, offered as a choice ("Growth"), never the default:** more a year than today's book in each of the three periods at both costs; Sharpe above SPY's in each; a worst drop at most
  three quarters of SPY's in each; and the same three in the whole account. If both pass, the one that earns more.
- If neither rule passes, nothing is built, and I write down what the mix would have done.

## Results 18: round 14, half rule and half market: both fail, nothing is built
A year, Sharpe above T-bills, worst drop, at 0.05% a side (0.10% changes no verdict; `scripts/corebook_mix_lab.py`):

| | 1987–2007 | 2007–2017 | 2018–2026 | Whole account, older | recent |
|---|---|---|---|---|---|
| Today | +10.2%, 0.71, −16.9% | +6.8%, 0.75, −11.9% | +6.9%, 0.48, −15.2% | +11.9%, 0.85, −21.5% | +14.1%, 0.86, −11.1% |
| A1 half 60/40 | +10.1%, 0.63, −19.4% | +7.0%, 0.76, −21.2% | +7.8%, 0.55, −17.7% | +12.9%, 0.92, −18.9% | +14.0%, 0.90, −9.6% |
| A2 half SPY | +10.8%, 0.56, −28.6% | +7.3%, 0.57, −35.8% | +10.3%, 0.61, −22.8% | +15.2%, 0.90, −23.0% | +16.8%, 0.93, −12.9% |
| SPY | +11.1%, 0.44, −47.5% | +7.6%, 0.44, −55.2% | +13.6%, 0.63, −33.7% | +12.0%, 0.57, −33.7% | +17.4%, 0.81, −18.8% |

- **Rule D:** both fail. Sharpe is lower than today's in 1987–2007, and the worst drops of 2007–2017 are 9 and 24 points deeper.
- **Rule O:** A1 fails (less a year than today in 1987–2007 at the lower cost). A2 meets everything but one point: its Sharpe since 2018 is 0.61, SPY's 0.63. A miss by a hair is a miss.
- **What A2 is:** more stocks, not more skill. It earns more because stocks rose, and it pays for that with twice the drop in 2008. In the whole account it looks best because 2017–2026 holds no 2008.

## Round 15: known dates (written 00:39 UTC, 24 December, before any run)
Again people who must trade, or wait, on a day everybody knows. New sources, free and without a key: the Treasury's own auction list (fiscaldata.treasury.gov) and the Fed's meeting calendar.

- **T1, Treasury auctions** (Lou, Yan & Zhang, Review of Financial Studies 2013): prices fall in the few days before an auction, because dealers make room, and recover soon after.
  IEF, every auction of 10-year notes: short for the 5 trading days up to and including the auction day, long for the 5 after it; where two auctions overlap the positions add up, at most ±1.
  Money sits in T-bills. 0.01% a side, 0.3% a year to borrow. I could not read the paper's exact windows, so 5 and 5 are mine; they are fixed here. After the paper: from 2013-09.
- **F2, the day before the Fed speaks** (Lucca & Moench, Journal of Finance 2015; data to 2011-03): SPY from 14:00 the day before a scheduled decision to 13:55 on the day (minute bars, 2007-04 to 2026-03),
  else T-bills. 0.01% a side. Reported too, not judged: close to close since 1994. After the paper: from 2011-04.
- **N1, only the nights:** SPY from each close to the next open, nothing during the day, no interest. 0.005% a side, as for the Nasdaq strategy. From 1993; there is no single paper, so its last check is 2015 on.

**Rule 1** as in round 5: Sharpe above T-bills at least 0.5 older and recent, at least 0.3 in both at ×2 costs, t ≥ 3, and at least 0.5 after the paper. Whatever passes gets the same extra checks
as round 5 (without the ten best days ≥ 0.3; three of four nearby settings ≥ 0.5 in both periods) and then Rule 2. Trials 117 → 120.

## Results 19: round 15 (00:39 UTC; Sharpe above T-bills): none passes, one near miss
| | From | Older | Recent | t | ×2 costs, older / recent | After the paper | A year (recent) | Worst drop | Rule 1 |
|---|---|---|---|---|---|---|---|---|---|
| T1 Treasury auctions, IEF | 2002 | 0.36 | 0.74 | 2.0 | 0.24 / 0.60 | 0.46 | +3.6% (+7.8%) | −12.6% | fail |
| F2 before the Fed, SPY | 2007 | 0.74 | **0.44** | **3.1** | 0.70 / 0.36 | **0.68** | +3.8% (+5.4%) | −5.8% | fail (recent) |
| N1 only the nights, SPY | 1993 | 0.47 | 0.82 | 2.9 | 0.23 / 0.58 | 0.44 | +7.4% (+12.8%) | −35.9% | fail |

- Auctions: the pattern is there after the paper too (IEF −1.4 bp a day before, +2.8 bp after, +0.7 bp on other days), but too small for a strategy alone.
- Fed days: the whole gain now comes before the announcement. Close to close, Fed days have lost 16 bp on average since the end of 2023.

**F2 on meetings nobody here has looked at (written 00:40 UTC, before fetching a single price).** The minute file ends in March 2026; six scheduled decisions followed (29 April, 17 June, 29 July,
16 September, 28 October, 9 December). Six trades prove nothing either way, so this cannot turn the fail into a pass. It only decides whether F2 is worth **watching** live on the Trial page, outside
the bundle and its verdict: yes if the six together made money after costs **and** three of four nearby settings (from 15:00; from the close; until 13:30; QQQ) keep a Sharpe of 0.5 over all
years; otherwise it is dropped.

## Results 20: Fed days on six unseen meetings: a small loss, dropped
SPY from 14:00 the day before to 13:55 on the day (5-minute prices from Twelve Data, not stored): 29 April −0.10%, 17 June −0.23%, 29 July −0.67%, 16 September +0.33%, 28 October +0.24%,
9 December −0.02%. Together **−0.57% after costs**. The nearby settings all held (0.71 to 0.94, QQQ 0.69), but the first condition fails, so F2 is not watched and no code for it goes into the app.
Starting at the close the day before looked best of all in the old data (0.94); on these six meetings it lost as well.

## Round 16: selling insurance through options (written 00:51 UTC, 24 December, before downloading anything)
Cboe publishes daily values of its strategy indices without a key. The fear premium (V1) failed through VIX futures; this is the slower, better documented way to earn it
(Whaley 2002; Israelov & Nielsen, "Covered Calls Uncovered", 2015). There are funds that follow such indices, so no options account would be needed.

- **O1, PUT:** each month sell at-the-money S&P 500 puts, the money in T-bills. **O2, CNDR:** each month sell a call and a put far from the price and buy protection beyond them; hardly any
  stock exposure. Costs: 0.45% a year for a fund, 0.9% at ×2.
- **Rule 1** as before (Sharpe above T-bills at least 0.5 older and recent, at least 0.3 in both at ×2, t ≥ 3), from 2002-08 (the T-bill data of these tests); after the papers: from 2016.
- **And it must be more than hidden stocks:** the return left after taking out its usual share of SPY's daily moves (one regression over all years) has t ≥ 2 at ×1 costs.
- Whatever passes goes to Rule 2 (10% and 20% of the account, from the Core book). Trials 120 → 122.

## Results 21: round 16, selling insurance: both fail
| | From | Older | Recent | t | A year (recent) | Worst drop | Left without its stock part |
|---|---|---|---|---|---|---|---|
| O1 PUT | 2007 | 0.39 | 0.71 | 1.9 | +6.6% (+11.7%) | −37.3% | −0.4% a year, t −0.3 |
| O2 CNDR | 2002 | 0.10 | 0.16 | 0.5 | +2.2% (+5.2%) | −23.4% | −0.5% a year, t −0.4 |
| SPY | 2007 | 0.50 | 0.80 | 2.4 | +10.6% (+17.2%) | −55.2% | |

Cboe gives daily values of PUT only from 2007, so its test starts there and not in 2002. Selling puts was 60% of the stock market and nothing on top. Dropped, no account test.

## Old and impossible prices (00:47 UTC): a gap in the real trade list, closed
Found by asking what one failed download does. Only SPY's date was checked before the weekly trades were listed. With DBC, EFA or ETH behind, the weights changed without a word (EFA 14.2% → 15.6%
with a price 15 days old, ETH 2.7% → 4.1% with one 40 days old). Now every fund and coin a portfolio chooses from must have its price of the check day (coins of the Core book: the day before, because
on a Friday evening their day isn't over). A close more than 30% (funds) or 60% (coins) from the median of the five before it holds the list back as well, and its history is downloaded again; the
largest real ones since 2005 and 2017 were 23.8% (VNQ, November 2008) and 48.7% (ETH, December 2017). Same rule for the saved decisions, the phone alert and the Alpaca orders.

## The live trial in a broken world (00:57 UTC)
Its whole clock on 207 real sessions (June 2025 to March 2026), with prices failing at random:

| | Sessions valued | Decisions missed: Nasdaq, rebalancing, calm | Held overnight by the Nasdaq strategy |
|---|---|---|---|
| Nothing fails | 207 of 207 | 0, 0, 0 | never |
| 20% of requests fail, 10% of minutes skipped | 207 of 207 | 4%, 13%, 4% | never |
| The same, and the app off on 13 days | 207 of 207 | 9%, 16%, 9% | never |

- Nothing broke and nothing was counted twice. The Nasdaq strategy's result moved between −2.5% and +1.8% over these ten months from missed decisions alone: with an app that is often off, the trial
  measures the app and not the strategy.
- **Changed because of it:** the two decisions made ten minutes before the close gave up after four minutes. They are now tried until two minutes before the close. The rules of the strategies and
  the verdict stay as fixed on 23 December.
- An outside check on round 3: Darmanin, "Retail Trader's Ruin" (arXiv 2607.20093, July 2026), tests moving-average crosses, RSI, candlestick patterns, volume and calendar rules on US stocks and indices.
  None shows an edge after costs.

## Round 17: the Core book's stock rules on 1927–1986 (written 01:00 UTC, 24 December, after downloading the file and before looking at a price)
New source: Kenneth French's data library, daily return of all US stocks and of T-bills from July 1926, free and without a key. Nothing in this app has ever seen a day before 1985.
Bonds, gold and other markets have no such daily history, so only the two stock rules can be checked, exactly as they are in the code and with the same simulator, week and 2.5% band:

- **E:** the "equity" part (SPY at 15% volatility, half of it below the 200-day average). **T:** the "trend" part's rule on stocks alone, with its 30% limit per market lifted, because there is only one.
- Costs 0.05% a side, as in the other long test, and 0.25% too: trading was dear in those years.
- **Passes, for each rule:** in 1927–1956 **and** in 1957–1986, at 0.05%: Sharpe above T-bills not below that of simply holding, and a worst drop of at most two thirds of holding's.
- **What follows:** nothing is switched off by a fail (the whole book was judged on 1987–2026), but the README and the Core book's page then say that its stock rules did not work before 1987. A pass is
  written down the same way. No new trials: nothing is chosen.

## Results 22: round 17, the stock rules on 1927–1986: one passes, one fails half
A year, Sharpe above T-bills, worst drop (`scripts/corebook_1926_lab.py`; by calendar years, because the exchange was open on Saturdays until 1952):

| | 1927–1956 | 1957–1986 | 1987–2026 (seen, for comparison) |
|---|---|---|---|
| Holding US stocks | +8.7%, 0.46, −84.1% | +10.1%, 0.39, −48.2% | +11.2%, 0.51, −54.6% |
| **E equity** at 0.05% | +8.6%, 0.70, −51.7% **pass** | +10.0%, 0.46, −26.2% **pass** | +9.2%, 0.56, −29.8% |
| E at 0.25% | +8.1%, 0.66, −53.4% | +9.5%, 0.42, −27.0% | +8.8%, 0.52, −31.0% |
| **T trend** at 0.05% | +8.8%, 0.73, −40.6% **pass** | +8.0%, 0.27, −33.8% **fail** | +9.7%, 0.61, −28.4% |
| T at 0.25% | +8.2%, 0.69, −43.5% | +7.3%, 0.20, −36.2% | +9.4%, 0.58, −28.5% |

- **The equity rule holds up on sixty years nobody had shown it:** about the yearly gain of holding, with roughly half the worst drop, twice. That is what it is for: a smoother ride, not a higher return.
- **The trend rule doesn't always work on one market.** From 1957 to 1986 it cost two points a year. In the book it is spread over ten markets, which this test can't show. Together with the narrow miss of
  results 13b this is the second mark against the trend part. It stays by the rule written above; the page and the README say it.

## Round 18: less trend, more of the equity rule (written 01:01 UTC, 24 December, before the run)
Round 17 gives a reason from outside the usual data. One variant, no search: **X1** swaps the two shares, trend 37.5% and equity 62.5% (today 62.5% and 37.5%). It becomes the default only by round 14's
Rule D: Sharpe above T-bills higher than today's in 1987–2007, 2007–2017 and 2018–2026 at 0.05% and 0.10% a side, a worst drop at most 1.5 points deeper in each, and both also in the whole account, older
and recent, at ×1 and ×2 costs. Otherwise the shares stay. Trials 122 → 123.

## Results 23: round 18: X1 fails, the shares stay
Sharpe above T-bills (worst drop) at 0.05%: 1987–2007 0.60 (−20.1%) against today's 0.71 (−16.9%); 2007–2017 0.70 (−15.3%) against 0.75 (−11.9%); 2018–2026 0.55 (−14.8%) against 0.48 (−15.2%). The whole
account since 2018 is a little better with it (+13.4% a year against +12.6%), but Rule D asks for all periods. Better lately and worse before is what fitting to the last years looks like.

## The day Yahoo blanks at night (01:01 UTC)
SPY's yearly figure in the lab changed by 0.1 points between two runs. Cause: from midnight UTC Yahoo leaves the close of the day that just ended empty for hours (open, high, low and volume are there).
The filler for missing days skipped "today" by New York date, so from 02:00 to 07:00 in Romania a first start or a full re-download lost the newest day. The header of the same answer holds the official close;
it is now used when it belongs to that day, without a second download. Stored prices were never affected.

## Round 19: the trend part spread over ten industries, 1927–1986 (written 01:17 UTC, 24 December, before downloading the file)
Round 17 tested the trend rule on one market. The app spreads it over ten. Kenneth French's ten US industry portfolios (daily, value-weighted, from 1926) take the places of the ten funds, with the rule
exactly as in the code: same look-backs, volatility targets, 30% limit, weekly check and 2.5% band.

- Compared with holding the ten in equal parts, set back every month at the same cost.
- **Passes** if in 1927–1956 **and** 1957–1986, at 0.05% a side: Sharpe above T-bills not below holding's, and a worst drop of at most two thirds of holding's. 0.25% is shown too.
- **Limits, said beforehand:** industries move together far more than stocks, bonds and gold do, so this is a hard test of spreading and no test of bonds or gold.
- Nothing is switched on or off by it and no variant is chosen, so the count stays 123. A fail is a third mark against the trend part and is written in the README; a pass is written the same way.

## Results 24: round 19: the trend part on ten industries fails, by a point
A year, Sharpe above T-bills, worst drop (`scripts/trend_industries_lab.py`):

| | 1927–1956 | 1957–1986 | 1987–2026 |
|---|---|---|---|
| Holding all ten, 0.05% | +9.0%, 0.49, −82.2% | +11.7%, 0.52, −47.1% | +11.3%, 0.54, −52.7% |
| **Trend, 0.05%** | +9.8%, 0.81, −52.5% **pass** | +11.6%, 0.59, −32.4% **fail** (−31.4% was the limit) | +8.6%, 0.51, −31.0% fail |
| Trend, 0.25% | +8.4%, 0.70, −55.2% | +10.1%, 0.45, −37.1% | +7.3%, 0.41, −34.4% |

- **Spreading helps:** in 1957–1986 the rule lost two points a year on one market and nothing on ten, and its Sharpe is above holding's. But the drop is a point too deep, and the rule said two thirds.
- **It is weaker lately and dear to trade:** since 1987 it earned less for its risk than holding the same industries, and at the trading costs of the old days most of the gain is gone. Until the 1970s part of
  the gain is also an illusion of the data: small shares traded late, so yesterday's index return leaked into today's.
- **What stands:** three marks against the trend part (13b, 17, 19), none of them large. It lowers the worst drop everywhere it was tried; it does not add return. Round 18 showed that swapping weight away
  from it was worse in 1987–2017, where bonds and gold are in the test. It stays, described as protection.

## Updating an old installation (01:32 UTC)
The version of 12 December was started on an empty folder, given settings, a watchlist and an open position, and then replaced by today's with the image's own install (Python 3.12, `uv sync --frozen --no-dev`).
Settings, watchlists and the position were kept, the trade list was right for its $25,000 at once, and every page opened without errors on a phone and a desktop size. The old version had found **no** stock signal in its
night-time first run, because of the blanked day described above; the new one fetched the day again and lists 72 on the watch list. Not tested: building the Docker image itself.

`orjson` is no longer installed (four known holes without a fixed version). It was only an optional speed-up inside `ccxt`; the three backup exchanges were checked without it.

## One T-bill share too few (01:36 UTC)
Seen on tonight's real European list with whole shares: $175 left over although a T-bill share costs $123. The number of shares was worked out twice, and 24 shares' money divided by the price can come out as
23.9999, which was cut to 23. It happened at many prices and always left money idle, never overspent. All three places now use one helper; `tests/engine/test_whole_shares.py` tries 2,300 price and size pairs.

## A file that was never in the repository (01:39 UTC)
Running the tests on a clean copy with the image's Python 3.12 (they normally run on 3.13, on this disk) showed that the saved list of 1,801 US stocks, the backup for the TradingView list, had been left out of git
since 2 December by the `data/` line in `.gitignore`. It mattered only on a very first start with
TradingView down (no stock list, tried again every hour): later runs fall back to the symbols already stored. The line now names only the app's own data folders and the list is in the repository.

## One hour on the daily use of the app (December 24, 17:50–18:50 UTC)
No new strategy tests in this hour; what was found by using the app on a live short trading day:

- **An open page never noticed a finished run.** Left open (a phone, a second tab), it kept yesterday's signals, trades and SELL alerts until it was reloaded. `Freshness.tsx` reads everything again when a run
  finishes, except the forms. Seen live: the page opened at 18:23 changed by itself seconds after the 18:23:53 end of the run.
- **A failed load looked like "nothing to do".** The trades card and the SELL alerts were simply left out. Now a banner says so, tries again every 20 seconds and goes away by itself.
- **A purchase at today's price was compared with yesterday's close**, which showed a profit or loss that never happened (−$27 on a $8,970 list) and changed the next trades' size a little. Until that day's
  close arrives a trade is worth what was paid: portfolios, signals and the account curve.
- **Trading hours came from a fixed text.** New York closed at 13:00 on December 24; London stays closed on Monday the 28th as well. `engine/hours.py` reads both calendars; the page and the phone alert show the next opening.
- **Trades listed hours before a new weekly check** could be reversed the same evening. The page advises waiting and the alert waits.
- **The live short day went as designed:** both closing decisions at 12:50 New York, the day valued after the 13:00 close, and the Core book's December 24 check saved in the first run after it: US stocks 13% → 37%,
  T-bills 32% → 10%, gold back with 3%. It buys at the close of December 28 in the live record.
- `e2e/pages.e2e.ts` opens every page with demo data at phone and desktop width and fails when a card runs past the margin (the signal page did).
- **A page left open during an update broke** at the next page change: the old page file was gone and the server answered with the home page. It now answers 404 and the page reloads into the new version (`e2e/update.e2e.ts`).
- Today's signal list no longer carries news headlines it never shows (over 100 KB compressed → 24 KB), and the program files are kept by the browser until the next update.

## Round 20: two reasons to hold less, or more (written 19:20 UTC, 24 December, before any run)
The Core book's two weak spots, by its own results: bonds held through years when they paid less than T-bills, and stocks halved in falls that were no recession. Each has one known remedy.

- **K1, bonds only when they pay for the wait** (Fama & Bliss 1987; Koijen, Moskowitz, Pedersen & Vrugt, *Carry*, 2018): in the trend part, TLT and IEF get nothing while the 10-year Treasury yield
  (^TNX) is at or below the 13-week T-bill rate (^IRX) at the week's last close. Everything else, the scaling to 12% volatility included, stays; so the other markets may get the room.
- **K2, half the stocks only in a slowdown** (the "growth-trend" rule, published on the blog Philosophical Economics in January 2016): in the equity part, SPY below its 200-day average is halved only while the
  unemployment rate (FRED, UNRATE) is above its own 12-month average. A month's figure counts from the 10th of the next month (it is published in its first week or so); today's revised figures, which differ
  little for this series. The scaling by SPY's own volatility stays.
- **Known beforehand:** I know that the curve was inverted in 2000, 2006–07, 2019 and 2022–24 and that 2022 had low unemployment, so I can guess the direction in some years. No result of the book with either rule was seen.
- Simulator, costs, data and periods as in round 12: 1987–2007 (old funds), 2007–2017, 2018–2026, without coins, 0.05% and 0.10% a side. Trials 123 → 125.
- **Adopted only if** the Sharpe above T-bills is higher than today's in **all three** periods at both costs, the worst drop at most 1.5 points deeper in each, and the gain over the 40 years at least 0.03.
  If both pass, they are also run together, and both are adopted only if the pair passes against the better one alone.

**Information, nothing is chosen from it** (2007-06 → 2026-12, today's book):
- **O1, open or close:** every test trades at the *next close*; the list says "New York opens at 16:30" and most people will trade then. What does the book earn when it trades at the next open instead?
- **O2, late:** the same trades placed 1, 2, 5 and 10 trading days after the day the test assumes.

## Results 25: round 20 (19:25 UTC): K1 and K2 both fail; the hour of trading doesn't matter, the week does
A year, Sharpe above T-bills, worst drop (`scripts/corebook_macro_lab.py`):

| | 1987–2007 | 2007–2017 | 2018–2026 | 40 years |
|---|---|---|---|---|
| Today, 0.05% | +10.2%, 0.707, −16.9% | +6.8%, 0.746, −11.9% | +6.9%, 0.482, −15.2% | +8.6%, 0.663 |
| K1 bonds only when they pay, 0.05% | +10.2%, 0.707, −16.9% | +6.8%, 0.749, −11.5% | +7.1%, 0.489, −17.9% | +8.6%, 0.663 |
| K2 half only in a slowdown, 0.05% | +10.7%, 0.753, −16.9% | +7.5%, 0.813, −11.9% | +6.8%, **0.460**, −16.9% | +9.0%, 0.695 |
| Today / K1 / K2, 0.10%, Sharpe | 0.679 / 0.678 / 0.728 | 0.716 / 0.718 / 0.785 | 0.452 / 0.458 / 0.432 | 0.634 / 0.634 / 0.669 |

- **K1 does nothing:** the trend rule was already out of bonds in most of those months, and the room went to others that fell in 2022 (worst drop 2.7 points deeper).
- **K2 helps for thirty years and hurts since 2018,** when stocks fell twice (2018, 2022) with unemployment low. It misses the rule in one period of three, so it is not adopted.
- **O1:** traded at the next open instead of the next close: +7.0% a year, 0.633, −15.1% against +6.9%, 0.628, −15.2%. **No difference.**
- **O2:** one or two days later than that: +7.5% and +7.7% (luck, not a rule). **A week late: the same return and a worst drop of −19.2%; two weeks late: +6.3% and −23.2%.** The page now says it next to the list.
- Found on the way: FRED hangs up on programs that call themselves "Mozilla", which ours did, so the third source for the VIX had never worked. Fixed.

## Round 21: a better stock fund in the equity part (written 19:30 UTC, 24 December, before downloading the portfolios or any price of the funds)
Six stock-picking versions failed in round 4 against the same 500 stocks in equal parts, with 50 names a month to trade. One fund does the same job for 0.15% a year, holds large companies by size, and needs no
trading by the user. The question here is only: **which fund should the equity part (37.5% of the Core book) hold?**

- **M: large US stocks with the best last year** (Jegadeesh & Titman 1993; fund MTUM). **Q: large US stocks with the highest operating profits** (Novy-Marx 2013; fund QUAL).
- **Data:** Kenneth French's daily value-weighted portfolios: *Big, high prior 12–2* from 1926 and *Big, high operating profitability* from 1963. Charged 0.75% a year: 0.15% fee and 0.60% for the trading inside
  the fund, which French leaves out. The real funds from their first full month (MTUM 2013-05, QUAL 2013-08) on, with their own prices.
- The rule (volatility, 200-day average) runs on the fund's own prices. The trend part keeps SPY. Weekly check, 2.5% band, simulator, periods and costs as in round 20. Without coins.
- **Known beforehand:** momentum's long record until 1993 is in the paper, 2009 was terrible for it, and I believe MTUM and QUAL are both near SPY since 2013, with a good 2024 for MTUM. No number of the book was seen.
- **Adopted only if** (a) in the book, Sharpe above T-bills is higher than today's in **all three** periods (1987–2007, 2007–2017, 2018–2026) at both costs, worst drop at most 1.5 points deeper in each, gain over the 40 years ≥ 0.03;
  (b) with the real fund alone from 2013 to now, the equity part has at least the Sharpe it has with SPY; (c) M only: the equity rule on 1927–1956 and 1957–1986 with the portfolio is not below the same rule on all stocks.
  If both pass, the one with the higher Sharpe in its worst period. Trials 125 → 127.

## Results 26: round 21 (19:26 UTC): neither fund is better, SPY stays
The Core book with each fund in its equity part: a year, Sharpe above T-bills, worst drop (`scripts/stock_fund_lab.py`):

| 0.05% a side | 1987–2007 | 2007–2017 | 2018–2026 | 40 years |
|---|---|---|---|---|
| SPY | +10.2%, 0.707, −16.9% | +6.8%, 0.746, −11.9% | +6.9%, 0.482, −15.2% | +8.6%, 0.663 |
| M momentum | +10.8%, 0.754, −16.9% | +7.3%, 0.773, −12.6% | +6.3%, **0.408**, −16.9% | +8.9%, 0.674 |
| Q quality | +9.9%, **0.679**, −17.0% | +7.0%, 0.777, −11.3% | +7.0%, 0.489, −15.8% | +8.5%, 0.660 |

- 0.10% a side gives the same verdicts. The equity part alone with the real funds since 2014: MTUM 0.597 against SPY's 0.679; QUAL 0.693 against 0.648.
- Momentum earned more before 1987 as well (0.583 against 0.463 in 1957–1986, 0.695 against 0.702 in 1927–1956). Since 2018 its sharp turns met a rule that reacts to volatility: out late, back in late.
- The stand-ins are fair: they moved with the funds at 0.95 and 0.97. Trials: 127.

## What to expect from your own money (assumptions written 19:49 UTC, 24 December, before any output)
The app says what the method did; it never says what that means for a starting sum and a monthly deposit. A card on Stats answers it. It is no test and changes no rule. Fixed beforehand:

- **Source:** monthly returns above T-bills of the Core book (no coins) and of SPY on the same months, June 1987 → November 2026, at 0.10% a side (the dearer of the two costs we always test).
- **A quarter of the average gain above T-bills is taken away from both**, month by month the same amount, so the swings stay. Tests look better than life, and US stocks were the world's best market in these forty years.
- **T-bill interest:** what T-bills paid over the last year, for the whole future.
- **Futures:** 4,000 of them, each made of whole twelve-month pieces of that history, drawn at random and the same pieces for both. Deposits arrive at the start of a month.
- **Shown:** the bad (1 in 10), middle and good (1 in 10) end, the chance to end below what was put in, the worst drop on the way; the plan, SPY and T-bills next to each other. Before tax. Coins are left out: nobody knows.
- If SPY's middle result is above the plan's, the card says so in its first line.

**Built (19:55 UTC)** as `app/engine/expect.py`, `scripts/expect_data.py` and the card on Stats. $10,000 and $200 a month for ten years ($34,000 paid in): the plan $46,600 / $58,900 / $74,000 (bad / middle / good),
SPY $41,200 / $68,100 / $104,300; typical worst drop 10% against 28%, in one of ten futures 17% against 47% (month ends). SPY's middle is ahead, and the card says so first.

**The owner's choice (20:01 UTC).** The card shows that the only dependable way to a higher middle result is more of the plain market, with its drops. So `strategies.core_book.market_pct` (default 0: nothing changes by
itself) keeps a part of the book in SPY whatever the rules say. It is no method and no claim: round 14 tested half rule, half market as a *replacement* and it failed. $10,000 and $200 a month, ten years, bad / middle end
and typical worst drop: 0% $45,800 / $57,800 / 11%; 25% $45,200 / $60,100 / 14%; 50% $44,100 / $62,500 / 19%; 75% $42,300 / $64,800 / 22%; 100% $40,400 / $66,700 / 28% (T-bills at 3.7%).
The warning "deeper than its test" moves with it: the part in SPY may fall as SPY did.

## Round 22: Crypto Pro, as it comes (written 20:10 UTC, 24 December, before downloading a minute)
The README says of Crypto Pro "not tested by our labs". It trades every few minutes at 40× by default, so it is the
part of the app where being wrong costs the most. This tests it as it is; nothing in it is tuned.
- **What runs:** the page's own code (`analyze`, `createSignal`, `tryReentry`, `planTrade`, `managePosition`…), cut
  out of `frontend/public/crypto-pro/index.html` and run in Node with a clock that moves a minute at a time. Default
  settings: 5-minute candles, stop 0.5%, first target 0.5%, second 2%, 40×, whole balance, 0.04%/0.02% fees, 0.02%
  slippage.
- **Data:** Binance spot, 1-minute candles, January 2024 to November 2026, the six coins of the default scan (BTC, ETH,
  SOL, BNB, XRP, DOGE), one bot per coin.
- **Simplifications, fixed now:** the page looks every 10 seconds, the test once a minute, at the minute's close.
  Inside a minute the stop is checked before the target, as the page itself does when it catches up after a pause. No
  funding is charged. The balance is put back to $1,000 after every trade, so that each trade weighs the same.
- **Passes** only if the average trade is above zero after costs, for the six bots together, in both 2024–2025 and
  2026, and with t above 2 on daily sums over the whole period.
- **Also shown, deciding nothing:** the same with no costs at all (is there an edge under the costs?), the other three
  timeframes, and how long $1,000 lasts when it compounds, started on each day.
- **If it passes:** the README and the page say so, with the numbers, and it stays paper only. **If it fails:** the
  Crypto Pro page shows the result next to the bots, in one sentence with the numbers. Existing bots and their settings
  are not touched either way.
- **Not added to the count of 127:** whatever comes out, this can't enter the account, and no version is picked.

## Results 27: round 22 (21:54 UTC): Crypto Pro's default rules fail, everywhere
First the replay itself, on 200,000 minutes of a random walk: without costs the average trade is 0.006% ± 0.011%, so the
harness makes no edge of its own.

| 5-minute candles, six coins | trades | average trade, % of the position | % of the balance | t |
|---|---|---|---|---|
| 2024–2025 | 92,761 | −0.105 | −4.0 | −37 |
| 2026 | 34,875 | −0.113 | −4.2 | −22 |
| Whole period | 127,636 | −0.108 | −4.0 | −43 |
| Whole period, no costs at all | 126,830 | +0.003 | +0.1 | 1.3 |

- **Every coin** loses between 0.10% and 0.11% a trade. Candles of 1, 3 and 15 minutes: −0.112%, −0.107%, −0.103%.
- **Without costs** the 15-minute version has the only sign of anything, +0.008% a trade (t 3.1); a trade costs about 0.11%,
  fourteen times as much.
- **How long $1,000 lasts:** the median start is halved after 0.6 days and at a tenth after 2.0 days. Not one start in three
  years escaped either.
- **Done, as the rule says:** the Crypto Pro page shows it with the numbers under the list of bots, and above the form for a new one; the
  preset and the README say it too. No bot or setting was changed.
- **A detail that costs money:** about twenty trades a day at 40× is a turnover of 800 times the balance a day, each way. No
  plausible signal pays for that.

## Everything at once, or in six parts? (assumptions written 22:20 UTC, 24 December, before any output)

A newcomer sees nine buys on the first day and asks this. It is a question about nerves, not a strategy: nothing is adopted or dropped, so it doesn't
count among the versions tried. Same data as "What to expect": monthly returns above T-bills of the Core book since June 1987, without coins.

- Every month of the history is a start. All at once: the whole sum from the first day. In parts: a sixth at the start of each of six months, the rest in
  T-bills. Both are compared after twelve months, above T-bills, per $10,000. Costs are the same for both and are left out.
- Shown: how often "at once" ended ahead, the average difference, and the worst of all twelve-month results of each. As they were, without the quarter
  taken off the gain; the share is also given with it, to see whether the answer depends on it.
- The app shows the result to someone who holds nothing yet, whichever way it comes out, in one or two sentences. It does not choose for them.

**Result (22:24 UTC).** 463 starts. At once ended ahead in 67% (64% with a quarter of the gain taken off), by $119 per $10,000 on average ($88). Its worst
year was −18.1%, in parts −12.8%; the year one start in ten falls below was about the same, −4.5% and −4.4%. SPY gives the same picture (68%, $188).
Shown under the first list of trades, to someone who holds nothing yet.

## Six hours on using the app with your own money (December 24, 18:51 – December 25, 00:51 UTC)

No new edge came out of rounds 20–22, so most of the time went into what a person needs to run the plan for years without losing track of it.

- **Your data.** Once a day everything except prices is saved to `backups/` and can be downloaded and restored (Admin, Health). Secrets are left out.
  The files are on the same disk as the app: a copy elsewhere is the owner's to make.
- **Money added or taken out** is entered with its date. It is neither profit nor loss, the trades are sized on the new amount, and the curve is compared
  with the same payments put in SPY. The payment and the capital are saved together or not at all.
- **Trades and profit by year**, with a CSV of every trade. The prices are the ones you entered: the app's own prices follow dividends and splits, which is
  right for returns and wrong for records. A part of a holding that was sold now counts as realised; before, only a holding sold in full did.
- **Phone alerts** wait and are sent later when ntfy is down, are never sent twice, and keep quiet at night. A run that hangs is noticed; trades still on
  the list two sessions after a check are told once more.
- **Access.** An optional password for the whole app. Changes asked for by another website in the user's browser are refused.
- **Alpaca paper.** Stops and targets outlive the first day, missed entries are cancelled, old exits are still seen.
- **What to expect** from a starting sum and a monthly deposit, and a setting that keeps a part of the plan always in SPY (off unless chosen).
- **First start.** A new installation shows how far the first download is instead of "nothing to do today", and a page that is open when a run ends shows
  the new results without a reload.
- **Pages.** Stats split into the plan and the daily signals; holdings with names, shares of the account and cash; labels and contrast for screen readers;
  browser tests for money, backups, the password and every page's width.
- **Containers.** Logs are capped, the image has a health check, and the README's Dockge example has the Crypto Pro brain.
- **Following the list, day by day.** A replay with the app's own decisions, lists and confirmations over real prices, January 2020 to December 2026: 1,754
  sessions, 1,493 trades at the next close. The follower ended at +191% (worst fall −18.3%), the app's record at +178% (−19.1%), SPY at +147% (−33.7%).
  The record pays trading costs and the follower here did not. Someone always three sessions late: +182%. These are the years the rules were partly built on,
  with a strong run of the coins in 2020–2021: a check of the machinery, not new evidence of an edge. From 2024 on the follower is behind SPY (+52%, SPY +60%).
- **What the replay found:** when the coins had grown past their share, the list asked for up to 3% more than the account's cash. Purchases now never cost more than
  the cash plus the sales; T-bills give way first. A shorter version of the replay runs with the tests.
- **An untidy follower:** one order in ten left out, purchases up to 3% short, money added and taken out, the app off for three weeks. January 2022 to June 2023:
  −8.4% next to the record's −7.9%; June 2020 to December 2021 in whole shares: +81.8% next to +83.6%.
- **With the European funds** (decided on US prices, bought in London): April 2024 to June 2025 +19.2%, record +18.4%, SPY +19.6%; July 2025 to December 2026 in
  whole shares +13.0%, record +12.7%, SPY +20.0%. The list works; the plan trailed SPY in both periods, with about half the worst fall in the first.
- **When things break.** A first start without internet says so; a run without one price fails instead of saying "ok"; without CoinGecko's list Bitcoin and Ethereum
  still come. A price file cut short by a power failure is downloaded again. A damaged database stops the start with the steps to put the backup back, and is never
  backed up over good copies; three days without a backup are told on the phone.
- **News** counts for a stock only when it names it: "(SWX:ROP)" is another company.
- **Screens.** Tablets get the bottom menu (their header overlapped); every page fits from 320 px, checked at five widths. After an update a browser loads 28 kB of
  new code instead of 155. Between runs the server holds about 380 MB instead of 700.
- **A real night.** On a fresh installation with real prices the crypto run started by itself at 00:15 UTC on December 25 and took 48 seconds: 100 of 100 coins, although
  CoinGecko refused its list (the saved one was used) and Binance's main address is blocked where this ran (its mirror answered). The day's backup had been made too.
- **Checks at the end.** 916 backend tests (also on Python 3.12, as in the container), 201 for the pages, 16 in a real browser at five widths, and a build and start from a clean
  copy of the branch. Not done: building the container image itself.

## The dollar, seen from Europe (assumptions and rule committed 11:08 UTC, 25 December, before any output)

The app counts in dollars. Someone who earns and spends in euros or lei has a second bet in the account: the dollar itself. Over the last year it went from 4.23
to 5.01 lei. Two questions, on the monthly returns of "What to expect" (Core book without coins, SPY) with the T-bill interest put back.

- **How much does it change?** Growth a year and the worst fall between month ends of the plan and of SPY, in dollars, in euros (ECB rates since January 1999) and in lei
  (since July 2005, when the new leu came). Only a description: shown in the app whichever way it comes out.
- **Should the dollar be hedged?** Funds with an "EUR hedged" class take the dollar out. A hedged month = the return in dollars + a twelfth of (euro short rate −
  dollar short rate) − 0.2% a year for the class. Euro short rate: 3-month interbank (FRED IR3TIB01EZM156N; after January 2026 its last value). Dollar: 3-month
  T-bills. For the plan, 1999–2012 and 2013–2026 apart: **hedged classes are recommended only if, in both halves, the hedged plan has a higher Sharpe
  above euro cash and a smaller worst fall than the unhedged one.** Otherwise the app says that hedging was not clearly better and nothing changes.
- A question about the owner's currency, not a new strategy; but the hedged plan is one more version tried: trials 127 → 128.

**Result (committed 11:11 UTC).** Growth a year and worst fall between month ends:

| | Counted in | Plan | SPY |
|---|---|---|---|
| Feb 1999 – Nov 2026 | euros | 7.7%, −23.9% | 8.5%, −60.7% |
| | dollars | 7.6%, −15.3% | 8.3%, −50.8% |
| Aug 2005 – Nov 2026 | lei | 10.0%, −12.8% | 13.4%, −31.7% |
| | dollars | 7.3%, −15.3% | 10.7%, −50.8% |

- For a euro account the dollar added nothing to the return over 28 years, and falls half as deep again. For lei it added 2.5% a year and softened the falls: the leu
  weakened when markets fell. That is history of one currency, not a promise.
- **Hedging: not recommended, by the rule.** 1999–2012 the hedged plan was better (Sharpe 0.71 against 0.43, worst fall −9.7% against −23.9%); 2013–2026 it was worse
  (0.61 against 0.93, −16.4% against −10.3%). Trials: 128.
- In the app: Positions shows the account in the currency you choose, each payment at the rate of its day, and says how much of the change was the dollar's.

## A slow rule for Crypto Pro (rule committed 11:12 UTC, 25 December, before any output)

Crypto Pro's own rules lose because they trade twenty times a day. Its engine can also follow two averages; on daily candles that is a few trades a year.

- **Rule tested, one version only:** daily candles (UTC), buy at the close when the 10-day average is above the 50-day one, sell at the close when it is below; long
  only, no leverage, no stop, whole balance. Costs 0.12% a side (0.10% fee, 0.02% slippage). Bitcoin and Ethereum, each alone, January 2018 – December 2026.
- **It becomes a preset only if**, for both coins and in both halves (2018–June 2022, July 2022–2026), it made money after costs and its worst fall was smaller
  than holding the coin. Its label then says what it did next to holding, better or worse. Otherwise no preset, and the page says that this didn't pass either.
- Trials 128 → 129. Known beforehand: trends in these two coins paid in earlier rounds, so a pass is no new evidence of an edge.

**Result (committed 11:18 UTC): passed, now a preset.** After costs, next to holding the coin:

| | 2018 – June 2022 | July 2022 – 2026 | All |
|---|---|---|---|
| Bitcoin, rule | +288%, −71% | +148%, −40% | +863%, −71% |
| Bitcoin, held | +45%, −81% | +147%, −65% | +259%, −81% |
| Ether, rule | +1,064%, −72% | +96%, −49% | +2,176%, −72% |
| Ether, held | +46%, −94% | +46%, −73% | +113%, −94% |

- In the newer half it made as much as holding Bitcoin, no more; the lead comes from sitting out 2018 and 2022. About ten trades a year, in the market half the time.
- Two coins chosen because they survived. It is the calmer way to hold them, not a machine for profit, and the preset's text gives the worst fall.

## Which account is too small for the plan? (rule committed 11:42 UTC, 25 December, before any output)

A new user with $2,500 and a fee of $1.50 per order is told that fees take 14% a year, or 4.8% with the wider band. Nothing says what to do instead.

- **Compared, all known already:** the Core book as it is (weekly, 2.5% band), with the 10% band, and a plain 60% US stocks / 40% medium US bonds, set back once a year (two
  orders). Without coins, 0.05% a side, on 1987–2007, 2007–2017 and 2018–2026, as in round 13.
- **What decides is one number:** the fee per order as a share of the money in the book. Tried from 0 to 0.2% (that is $1 on $500).
- **Rule:** at each share, the app names the one with the highest Sharpe above T-bills in its **worst** of the three periods, after fees. From the first share at which the
  60/40 is best on, the app says plainly that the plan isn't worth it for that account, shows the figures, and says what helps: a broker without a minimum fee, more
  money, or the simple mix. If the 60/40 is best nowhere, the page keeps its present text.
- Nothing is searched for or picked by its past return, so the count stays at 129.

**Result: the 60/40 is best at every share of the rule, also without any fee.** A year, Sharpe above T-bills, worst drop:

| | 1987–2007 | 2007–2017 | 2018–2026 | Worst Sharpe |
|---|---|---|---|---|
| No fee: Core book | +10.2%, 0.71, −16.9% | +6.8%, 0.75, −11.9% | +6.9%, 0.48, −15.2% | 0.48 |
| No fee: Core book, 10% band | +9.3%, 0.61, −18.6% | +6.4%, 0.75, −13.5% | +6.8%, 0.47, −15.7% | 0.47 |
| No fee: 60/40 | +9.9%, 0.52, −23.8% | +7.3%, 0.69, −30.0% | +8.7%, 0.58, −21.3% | **0.52** |
| $1 on $10,000: Core book | +8.4%, 0.50, −17.4% | +4.5%, 0.50, −13.8% | +4.7%, 0.26, −16.5% | 0.26 |
| $1 on $10,000: 10% band | +8.7%, 0.55, −18.7% | +5.7%, 0.66, −14.4% | +6.1%, 0.40, −16.1% | 0.40 |
| $1 on $5,000: 10% band | +8.2%, 0.48, −18.9% | +4.9%, 0.58, −15.4% | +5.3%, 0.32, −16.6% | 0.32 |
| $1 on $2,000: 10% band | +6.5%, 0.28, −19.3% | +2.8%, 0.33, −18.3% | +3.1%, 0.09, −17.9% | 0.09 |

(The 60/40 loses less than 0.1% a year to the same fees.)

- **What the app says, by the rule:** with any fee per order, that a plain 60/40 has been the better choice, with the figures at the reader's own fee, and what helps. Without a fee, that it
  was the better one by this measure too. That the drops were up to twice as deep is said with it: it is the price, not an excuse.
- Without a fee the lead is small (0.52 against 0.48) and comes from one period; the Core book had the higher Sharpe in the other two. With a fee it is not close.
- **Coins were left out**, as announced. *Looked at afterwards, outside the rule, so it proves nothing:* on 2018–2026, 60/40 with 10% in the crypto trend made +13.2% a year, Sharpe 0.89, worst
  −19.0%; the app's account in the same simplified replay +12.3%, 0.84, −21.4%; the Core book without its coins and with the crypto trend +11.5%, 0.84, −20.4%. The two that are not the app
  are new versions of the account, so they count: trials 129 → 131. The default stays: these are the years in which the 60/40 is known to have done better, and in 2008 it fell 30%.

### The simple mix as a choice in the app (rule committed before any output)

The app checks once a week and trades what is far enough off; the 60/40 above was set back once a year. The choice is offered only if the app's way of keeping it does the same:

- **One version:** 60% US stocks, 40% medium US bonds, checked weekly, traded only when the split is off by 10 points or more. 0.05% a side, no coins, the same three periods.
- **Offered only if**, in each period, its Sharpe above T-bills is at most 0.03 below the yearly one's, its worst drop at most 1.5 points deeper, and it asks for no more than two orders a year on
  average. Otherwise the app keeps only the statement. It is a choice; the default stays the tested plan. Trials 131 → 132.

**Result: offered.** Kept the app's way +9.9%, 0.525, −23.8% | +7.6%, 0.679, −30.3% | +8.8%, 0.569, −21.4%, next to +9.9%, 0.523, −23.8% | +7.3%, 0.694, −30.0% | +8.7%, 0.577, −21.3% set
back once a year; 0.4 to 1.0 orders a year. It is *Admin → Strategies → Core book → What it follows*, and a button next to the statement about fees. Trials: 132.

### "What to expect" with the simple mix and your own fee (assumptions committed before any output)

- A third line, the simple 60/40, made like the other two: its monthly returns above T-bills since June 1987, kept the app's way (weekly check, 10 points), 0.10% a side, a quarter of the average
  gain taken away, the same twelve-month pieces.
- The fee per order from the settings is taken from the money every month: for the plan its orders a year at the band in use (213 at 2.5%, 72 at 10%), for the mix one order a year, and for the mix
  and SPY one more for each deposit. The drop shown stays the one of the returns alone.
- Description only: no rule depends on it, no version is added.

## Undervalued stocks finder (rules committed before any result)

Asked for by the user: find undervalued stocks. Two separate things: a tested question (does buying cheap stocks earn more?) and a list the user can read.

### The question and its rule

The exact list below can't be tested on the past: free company figures from before the last five years, as they were known then and with the companies that disappeared, don't exist. Ken French's data library does
have the monthly returns of portfolios of cheap US stocks, dead ones included. So two versions, both value-weighted, both less 0.5% a year for trading:

- **V1, cheap:** a third each in the cheapest tenth by earnings, by cash flow and by book value (E/P, CF/P, BE/ME deciles, highest).
- **V2, cheap and profitable:** a quarter each in the four portfolios with the two highest book-to-market fifths and the two highest operating-profitability fifths (25 portfolios BE/ME × OP).

Periods: Jul 1963–Dec 1989, 1990–2006, 2007–latest. Against the whole US market of the same library.
**Rule:** a version goes on to the whole-account test only if its Sharpe ratio is above the market's in all three periods AND its yearly return is above the market's in the last one.
Otherwise the finder is information: a list for the user's own research, outside the plan, and it says so in the first line. Two versions are added to the count of tested methods either way.

### The list

- **Which stocks:** main listing of common stocks on NASDAQ, NYSE and AMEX, price $5 or more, company worth $1 billion or more, $5 million or more traded a day.
- **Cheap:** the mean of three ranks among all of them (0–100, 100 = cheapest): operating profit ÷ enterprise value; free cash flow ÷ market value; net profit ÷ market value, with the lower of the last twelve
  months and the last fiscal year, so a one-off gain doesn't make a company look cheap. Banks, insurers and property (sector Finance): net profit and book value ÷ market value only.
- **Sound (it isn't cheap because it is broken):** a profit in the last twelve months and in the last fiscal year; free cash flow above zero (not asked of Finance); return on assets in the upper half (of its own
  sector for Finance); net debt at most 4 × EBITDA (not asked of Finance); sales not down by more than 10% in a year; Piotroski score 5 or more.
- **The list:** the twenty with the highest cheap rank that are sound, at most five from a sector. All the others stay visible, with the checks they fail.
- **"Priced like its sector":** the price at which its three measures would equal the middle of its sector; the middle of the three. A comparison, not a forecast.
- **Tracked from now on:** on the first run of each month the twenty are written down with their prices and followed next to SPY. Judged after 12 months at the earliest.
- **Added before the first list was looked at:** figures come from TradingView's scanner, which the app already asks for its list of stocks (one request, no account, no name). A figure it doesn't have counts as a
  check not passed, except the Piotroski score of Finance, which it doesn't work out. The sector is too wide for "priced like" (a bank next to a property fund): the industry is used when it has ten companies or
  more in the list, otherwise the sector.

**Result (data to October 2026, after 0.5% a year):**

| | Cheap | Cheap and profitable | Whole market |
|---|---|---|---|
| 1963–1989, a year (Sharpe) | 15.5% (0.52) | 15.3% (0.48) | 10.7% (0.30) |
| 1990–2006 | 16.3% (0.78) | 18.9% (0.82) | 10.9% (0.51) |
| 2007–now | 8.9% (0.43) | 8.9% (0.41) | 10.9% (0.64) |
| Whole time | 13.6% (0.54) | 14.2% (0.54) | 10.8% (0.46) |
| Worst fall | −54.5% | −54.9% | −50.3% |

Cheap stocks ended ahead of the market in 77% of all ten-year stretches, but since 2007 they earned 2% a year less, with a lower Sharpe ratio. **Both versions fail the rule.** Since January 2024 alone (looked at afterwards, no part of the rule): 23.6% against 18.8%
a year. The finder is a list for the user's own
research, outside the plan. 134 versions tested.

**Checked against a second source (Yahoo's company accounts, December 25):** for the twenty of the list and seven large companies, net profit, market value and book value agree within a few percent for nearly all;
operating profit and free cash flow differ where the two sources define them differently (leases, one-off items).

### Cheap and strong together (rule committed before any result)

- **V3:** half in V1 (cheapest tenth, less 0.5% a year), half in the tenth of US stocks that rose most over the last twelve months without the last one (Ken French's momentum deciles, value-weighted, less 2.5% a
  year because it changes every month), set back to halves monthly. Same periods, same market, **same rule** as V1 and V2: Sharpe above the market's in all three periods and more a year in the last. One more version.

**Result:** 16.4% a year (Sharpe 0.55) in 1963–1989, 15.9% (0.71) in 1990–2006, 10.0% (0.50) since 2007, against 10.7% (0.30), 10.9% (0.51) and 10.9% (0.64) for the market. Better than cheap alone in two of three periods,
and **it fails the rule** in the last one. The finder marks the cheap stocks that rise again (price above its 200-day average and up over the year); no money follows. 135 versions tested.

### Europe, Bucharest included (rules committed before any result)

- **Same list for Europe:** the same measures, checks, twenty places and five per sector, compared among European companies only (main listings in Germany, France, the UK, Italy, Spain, the Netherlands, Belgium, Switzerland,
  Sweden, Norway, Denmark, Finland, Austria, Portugal, Ireland, Poland, Greece, Romania, Czechia and Hungary). Figures in dollars, share price in its own currency.
- **Compared:** worth $100 million or more, traded for $50,000 a day or more; no lowest price (small prices are normal there). **On the list of twenty** only: worth $500 million or more and $1 million or more a day.
  A country can be chosen, so every company of the Bucharest exchange that is big enough to compare is seen with its place in Europe.
- **The test, E1:** the large European companies with the highest book value for their price (Ken French, Europe, 6 portfolios ME × BE/ME, "BIG HiBM", value-weighted, in dollars), less 0.5% a year, against his European
  market. Periods: Jul 1990–2006 and 2007–latest. **Rule:** as before, a higher Sharpe ratio in every period and more a year in the last. One more version.
- **Result (not met):** 12.4% a year against 10.5% in 1990–2006 (Sharpe 0.56 against 0.48), 4.7% against 5.3% since 2007 (0.25 against 0.29), whole time 8.1% against 7.6%, worst fall −66% against −59%, ahead in 47%
  of the ten-year stretches. Information only, like the US list.
- **Followed:** the European list is written down once a month too and followed in dollars, dividends included, next to VGK (all of developed Europe).
