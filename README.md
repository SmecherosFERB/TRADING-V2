# TRADING-V2

A personal trading app for **US stocks** and **crypto**, built on **free data only** and on one rule: **money goes only
where the tests put it.** After every close it:

1. tells you **which trades to place** for the two portfolios that hold the money: the **Core book** (90%) and the **fast
   crypto trend** (10%), at live prices, and keeps your account value once you confirm them;
2. scores the **market regime** and scans ~1,800 stocks and 100 coins for 3 daily setups. These signals are
   **watch only**: they did not beat chance (see *Do the signals beat chance?*), so they get no money unless you switch it on;
3. tracks every signal and every portfolio decision to its result, in a journal nobody can edit;
4. runs a **live trial**: four promising strategies traded in real time, on paper, at the minute their rules ask for
   (see *Live trial*).

> ⚠️ Not financial advice, and it never places orders. Past results do not guarantee future results.
> The decision to enter a trade is yours.

## Quick start

### With Docker (recommended)

```bash
docker compose up -d --build
```

Open <http://localhost:8000>. Data (price history, signals, settings) is kept in the `data/` folder.

To run it from Dockge or any compose UI without cloning, build straight from GitHub:

```yaml
services:
  trading:
    build:
      context: https://github.com/SmecherosFERB/TRADING-V2.git#claude/youthful-fermat-24c0bv
    image: trading-v2:latest
    container_name: trading-v2
    ports:
      - "8000:8000"   # change only the left side, e.g. "3445:8000"
    volumes:
      - ./data:/data
    environment:
      TZ: Europe/Bucharest
    logging: &logs   # without this Docker keeps every log line forever
      driver: json-file
      options: { max-size: 10m, max-file: "3" }
    restart: unless-stopped

  # only if you use Crypto Pro and want its bots to trade (on paper) while no browser is open
  crypto-pro-brain:
    build:
      context: https://github.com/SmecherosFERB/TRADING-V2.git#claude/youthful-fermat-24c0bv:brain
    environment:
      TV2_URL: http://trading:8000
      TZ: Europe/Bucharest
    volumes:
      - ./data/brain:/auth:ro   # its key, when the app has a password
    depends_on:
      - trading
    logging: *logs
    restart: unless-stopped
```

Both containers restart by themselves after a reboot. `trading` reports "healthy" once the app answers.

### Without Docker

You need [uv](https://docs.astral.sh/uv/) and Node 22.

```bash
cd frontend && npm install && npm run build && cd ..
cd backend && uv sync
uv run uvicorn app.api:create_app --factory --port 8000
```

For development: `make dev` (backend with reload on :8000 + Vite frontend on :5173).

### Demo data (no internet)

```bash
make demo
```

Generates **fictional** signals with the real engine on synthetic prices. The UI shows a "DEMO DATA" banner.

## First run

**Five questions first.** Today asks how much money the plan gets, whether your broker is in the EU or the UK (then the list names the European funds), whether it sells parts of a
share, its smallest fee per order, and your currency. The list of trades is worked out from the answers; all of them can be changed later in Admin.

On first start the app downloads **10 years of history** for ~1,800 stocks and 100 coins. The funds and coins of your portfolios come first, so **the list of trades is there within a
minute** (20 seconds in our last test). The rest takes from a few minutes up to an hour, depending on the free sources' rate limits (seven minutes in our last test). **Today** shows how
far it is and fills in by itself; if a source doesn't answer, it says so and tries again every hour.
Later runs are incremental. You can start a run manually with **Run now**.

Automatic runs (while the app is running):
- **Live trial:** every minute of the New York trading day, and a few minutes after midnight UTC for the coins;
- **Stocks:** Mon–Fri, 16:20 New York time, trading days only;
- **Crypto:** daily at 00:15 UTC;
- on startup and every hour, any session missed since the last successful run is caught up.

All times can be changed in **Admin → Advanced settings**.

## What to do today

**Today → Trades to place** lists what the portfolios need: sells first, how many shares or coins, the price right now and
the amount. Place them with your broker, correct quantity or price if yours differ, press **I placed these**. Your
account value, open profit and the next trades then follow what you really hold ("Take back" undoes the last list).
Portfolios are checked weekly, and nearly every week a few shares change: about 215 orders a year, mostly small.

**Everything at once, or in parts?** The first list asks for the whole sum. In 463 starts since 1987 (without coins) that ended the first year ahead of
six monthly parts in 67% of cases, by $119 per $10,000 on average; the worst first year was −18%, against −13% in parts (`scripts/start_lab.py`).

**Money added or taken out** goes under *My positions → Money added or taken out*, with its date. The trades are then sized on the right amount, and
neither the curve's step nor the return counts it as a profit or a loss. Small amounts wait in T-bills until a change is big enough to trade.

The list never asks for more than the cash you have plus what its sales bring in. If you leave out a trade or buy a little less, nothing breaks: the next weekly
list starts from what you really confirmed. In a replay of 2020–2023, someone who skipped one order in ten, bought up to 3% too little and had the app off for
three weeks ended within two points of the app's own record.

**Your trades and each year's profit** are at the bottom of the same card (*Trades and profit by year*), with a CSV file of every trade: date,
units, the price you entered, and the profit of each sale against the average price you had paid. Dividends and splits don't change these prices.
Dividends, interest and fees aren't in the file; for tax, your broker's yearly statement is what counts.

**Next to SPY:** the same card shows what the same money, paid in on the same days, would be worth in SPY with dividends, before costs and tax. SPY is bought halfway between that day's open and close. It is
the question the whole app has to answer, asked about your own account. Less than a year of it says little.

**Next to the plan:** below that, what the same money would be worth had every trade been placed as the plan asked. It tells whether a gap comes from the
rules or from trades left out, placed late or at other prices. A few tenths of a percent, and up to about 1% a year, are normal.

**If your broker charges a minimum per order, this matters more than anything else on this page.** At $1 an order that is about 2.1% a year of a
$10,000 account, at $3 it is more than the Core book earns above T-bills. Enter the fee under *Admin → Settings → Costs* and Today shows what it costs you.
*Admin → Strategies → Core book → Smallest change to trade* at 10% asks for about 72 orders a year. Before fees it did worse on older years;
after fees, the Core book alone, without coins, on 2018–2026:

| A year, after the fee | $5,000, $1 | $5,000, $3 | $10,000, $1 | $10,000, $3 | $50,000, $3 |
|---|---|---|---|---|---|
| Standard (2.5%) | +2.6% | −19.8% | +4.9% | −0.3% | +5.7% |
| At 10% | +5.4% | +2.3% | +6.1% | +4.7% | +6.4% |

**With any fee per order, a plain 60/40 has been the better choice** (60% US stocks, 40% medium US bonds, set back once a year). Compared by its worst of three periods since
1987, it was ahead at every fee, and slightly ahead even without one (Sharpe 0.52 against 0.48; the Core book was better in the other two periods). Its price is the drop: −30%
against −12% in 2007–2017. Coins are left out of both. Today shows the figures at your own fee as soon as you enter it. Reproduce with `scripts/small_account_lab.py`.
The button next to them (or *Admin → Strategies → Core book → What it follows*) makes the app keep that mix instead: it trades only when the split is 10 points off, about one order a year, and
puts each deposit into the fund that is furthest below its share. In the test this did the same as setting it back once a year. The tested plan stays the default.

If your broker doesn't sell parts of a share, turn on *Admin → Settings → Trade plan → Whole shares only*: the list then rounds to whole shares
and puts what is left in T-bills. Until a run has fetched every price, up to the last weekly check, the page says so instead of listing trades.
When the next close brings a new check, the page advises waiting for it (and the phone alert waits too), so you don't pay for the same trade twice. It also shows, in your own time, when New York or London opens next, with holidays and short days.
A trade newer than the last close is valued at the price you paid until that day's close arrives.

An open page refreshes itself when a run finishes, and a red banner says so when something could not be loaded. On a phone, "Add to Home Screen" gives the app its own icon and opens it without the browser's bars (Android may need HTTPS for that).
At the prices of December 2026 that works from about $2,000 with the European funds and $5,000 with the US ones (under 5% of the Core book ends up in the wrong place); with $1,000 it is 15–19%.

**In the EU or the UK?** Brokers there [don't sell US-listed ETFs](https://www.interactivebrokers.com/support/faq/content/priips-overview-1117389637)
(SPY, IEF, BIL…) to private clients. Set *Admin → Settings → Trade plan → Funds you can buy* to **european** and the list names funds they
do sell, with the ISIN code: the same decisions and the same money per market, in US dollar lines from London. In a 2019–2026 replay the Core
book made 10.1% a year with them and 10.6% with the US funds, with the same kind of drops (`scripts/european_funds_lab.py`).

### Signals: BUY, WAIT, SKIP — and SELL

By default signals are **watch only**. If you put money on a strategy (*Admin → Strategies*), its signals work like this:

Each signal shows an **action** with a concrete order:

| Action | Meaning |
|---|---|
| **BUY** | Confirmed: e.g. "Buy stop 10.31 · stop 8.85 · target 13.23 · 34 shares" |
| **BUY ½** | Would be confirmed, but the market allows only reduced entries — the size is already halved |
| **WAIT** | Shows exactly what is missing (score below threshold, too few cases, portfolio limit, already holding it) |
| **SKIP** | Vetoed, no-entry market, or negative history |
| **EXPIRED** | The buy order already filled or expired — don't chase it |

**My positions.** After you place the order with your broker, press **I bought this** on the signal page. The app then
watches the position after every run and raises alerts (shown on **Positions** and in an **Action needed** card on Today):
**SELL** when the stop is hit, the 2R target is reached, the 20-day time limit is up, or a share-offering filing appears;
**Review** for a bad headline (investigation, dilution…) or earnings within 2 trading days. You can move the stop
(e.g. trail it into profit), dismiss an alert to keep the position, and record the sale with **I sold it** — the page
keeps your own results (win rate, average R, P&L).

**Portfolio limits** (Admin → Advanced settings → Portfolio risk): total open risk ≤ 6% of capital, at most 8 positions and 2 per
sector (crypto counts as one sector). New BUYs are resized to fit, or wait, highest score first.

## Reading a signal

The signal page opens with a large daily chart (entry, stop and targets drawn on it) and, beside it, the **trade plan** as
one block: what to do today in one sentence ("Buy 4 shares with a buy stop at 257.65"), any reason the size changed
(earnings, risk limits), the price ladder from the highest level down (3R, 2R, entry, stop, each with its distance
from the entry), today's quantity, risk and position value, the exit rule, and the "I bought this" button. Odds,
news, score and checklist follow below.

![Signal page, dark](docs/screenshots/signal-dark.png)
![Signal page, light](docs/screenshots/signal-light.png)

| Status | Meaning |
|---|---|
| **Confirmed** | score ≥ 70, regime allows entries, positive history on a large enough sample |
| **Watch** | score 50–69, or regime allows only reduced entries, or the historical sample is too small |
| **No buy** | regime allows no new entries, or the setup's history is negative |

- **History**: win rate from past occurrences of the setup (on the symbol if it has ≥ 10 cases, otherwise across the universe with ≥ 30 cases).
- **Expectancy**: average result per trade in multiples of risk (R). +0.5R = on average you make half of what you risk.
- The simulation includes costs (0.1% stocks, 0.2% crypto), exits at the stop, the 2R target or after 20 days; if stop and target are both hit on the same day it counts as a stop.
- Universe history is slightly optimistic (today's list has no delisted names). **The Stats page is the source of truth.**

**Position size.** Each signal stores the capital, risk and regime it was sized with. When the regime allows only reduced (or no) entries, risk per trade is halved (Admin → Advanced settings → *Risk in a reduced regime*). If you change your capital or risk later, the signal page shows the plan re-sized with your current settings next to the original.

**Uncertainty & warnings.** Win rates come with a 95% range (9 cases at 78% really means ~45–94%). The signal page warns when history and Monte Carlo disagree, when the 2R target is above the 52-week high, and when the stop is wider than 10% of entry (setting). Universe history uses the same market state as the signal day when it has enough cases, otherwise all market states — the page says which.

**Get a second opinion from Claude:** on any signal page, **Download .md** saves a self-contained Markdown file (request, signal, plan, odds, outcome, regime, news & sentiment, key levels, last 120 daily bars and how the app works). For stocks it also includes sector/industry, float, short interest, a pre-market snapshot, insider transactions (Nasdaq: 3/12-month buys and sells, net shares, latest trades) and the sector ETF's trend as of the signal date. For every signal: SPY/QQQ levels (vs SMA50/200 and the 52-week high, as of the signal date), the signal day's VWAP and range from 5-minute bars (Yahoo keeps these ~60 days), your catalyst-calendar events, and the biggest recent moves with dated news search results for each move (labelled "may be unrelated"). Attach it to a Claude chat and send.

## News, sentiment & vetoes

Before a signal is stored, the app checks (for that signal only):

- **Earnings guard** (stocks) — next report date from TradingView (fallback: Nasdaq), refreshed in every run while an
  order still waits for its entry, and re-checked against *today* every time the page shows what to do (not only on the
  signal's day):
  - report today or within **5** trading days → **SKIP** ("a report gap can jump over the stop");
  - report within **10** trading days → **BUY ½** (half size: you would likely still hold it on the report); together with
    a reduced-entry market this makes a quarter size.

  Each signal strategy has its own windows in *Admin → Strategies → (strategy) → Earnings guard* (0 switches either off).
  Alpaca paper orders follow the same sizes. This is a risk rule, not a measured edge: free historic report dates are not
  good enough to back-test it honestly.
- **Catalyst calendar** — events you enter yourself (clinical readout, conference, regulatory date, other) on the Signal page or **Admin → Account → Catalyst calendar**. An event marked *Block signals* within 5 trading days of the signal (signal day included) → **No buy**. Events added later show on the Signal page right away but never change a signal that is already stored.
- **SEC filings** (stocks) — the company's filing list via Nasdaq (official SEC filings; **no name or email is sent anywhere**). A share-offering prospectus (424B4/424B5) filed in the last 30 days → **No buy**, quoting the filing and date. A shelf registration (S-3, S-3ASR, S-1, F-3, 424B3) in the last 90 days → a warning only ("the company can sell new shares"). 424B2 is ignored (structured notes and bond deals), and companies that file many 424Bs (banks running notes programmes) are never vetoed on them.
- **Dilution headlines** — used only when the filing list can't be loaded: a Google News search for offerings over the last 30 days, keeping only headlines that name the ticker.
- **Headlines from the last 7 days** — Yahoo Finance RSS (fallback: Google News), tagged by keywords: earnings, guidance, M&A, FDA, upgrade/downgrade, legal (lawsuits — informational only), and the **veto tags**: *share offering/dilution* and *investigation/fraud* for stocks, *hacked/exploited* and *delisting* for crypto (a crypto veto needs the coin's ticker in the headline, since crypto feeds carry industry-wide news). A veto quotes the headline so you can judge it.
- **StockTwits sentiment** — share of bullish messages and message rate vs normal. Crowded (≥ 85% bullish and ≥ 3× the usual rate) → −10 points; bearish (< 35% bullish) → −5. Sentiment never adds points.

The Signal page shows a **News & sentiment** card, a **Catalyst calendar** card and (stocks) **Insider transactions**; the Today table marks upcoming earnings and vetoed signals.
Vetoed signals are still tracked, and **Stats → Daily signals → Vetoed vs not vetoed** shows whether the vetoes actually help.
If a source is down, nothing is blocked — the card says which source was unavailable and the error is in **Admin → Logs**.
All windows, thresholds and each veto can be changed in **Admin → Advanced settings → News & sentiment**.

## Undervalued stocks (Find)

**Find**, in the menu. Twice a day at most, the app asks TradingView's scanner for the figures of every US company (one request, no account, nothing about you)
and compares the ~2,000 worth $1 billion or more:

- **Cheap** is the mean of three ranks: operating profit for what the whole business costs, free cash flow and net profit for what the shares cost. A profit that came only once doesn't count.
  Banks, insurers and property are ranked by profit and book value.
- **Sound** means it passes six health checks: profit, cash, return on assets, debt, sales and the Piotroski score. The list holds the twenty cheapest sound ones, at most five from a sector.
  *All the cheapest* shows the rest too, with the checks they fail.
- Tap one for what $100 of it buys, what it would cost at the price of its peers (a comparison, not a forecast), and what to know first: a fallen price, a one-off profit, results due soon.
- **Look up** any US stock and the card *Is it cheap?* says where it stands.

- **Europe** (the switch at the top) does the same for ~2,100 companies on twenty exchanges, compared among themselves. Choose an exchange, Bucharest too, to see every company of it that is big enough,
  with prices in its own currency and sizes in dollars. The list of twenty holds only those worth $500 million or more.

**It is for your own research; the plan buys none of them.** Portfolios of cheap US stocks (Ken French's library, dead companies included, after costs) made 13.6% a year since July 1963 against
10.8% for all stocks, but 8.9% against 10.9% since 2007. Half in them and half in the fastest-rising stocks did a little better (10.0% since 2007), still behind. All failed the rule written down before the test (`backend/scripts/value_lab.py`). Each month's list is written down once and followed next
to SPY (Europe: VGK), so in a year you can see whether it was worth anything. Large cheap European stocks failed the same rule: 4.7% a year since 2007 against 5.3% for all of Europe.

## Look up any stock, fund or coin

**Find**, in the menu (or **Look up** on Today and on any signal page). Type a name or a symbol: US stocks and funds, foreign listings
(TLV.RO, VWCE.DE) and coins, whether the app follows them or not. The page shows, in plain words:

- the price and a chart; its 1, 3, 6 and 12-month trends, as the Core book counts them;
- what $1,000 in it feels like: a usual day, the worst day, the deepest fall, and how wild it is next to SPY;
- what $1,000 put in 1, 5 and 10 years ago is worth, next to SPY;
- whether you hold it, whether the portfolios can hold it, and its last signal. **Watch** adds it to the nightly scan;
- the news: pick a window (24h, 48h, 72h, 1 week) and in about 10 seconds the app gathers Yahoo Finance, Google News, Nasdaq, Finviz, Benzinga
  (stocks) or Cointelegraph / CoinDesk (crypto), **StockTwits**, **Reddit** and **Hacker News**, newest first. Duplicates are merged, results
  that don't name the company are dropped, and each source's count (or "unavailable") is shown. Kept for 10 minutes.

It informs you; it is not a signal to buy. Names are searched on Yahoo Finance, which receives only the text you type. Prices of symbols the app
does not follow are downloaded for the page and not kept.

**Reddit:** read through its public search, which Reddit may refuse from some connections. For reliable access, create
a free app at reddit.com/prefs/apps (type "script") and paste its ID and secret in **Admin → Advanced settings → News**. They
stay on your server (the secret is never shown again in the page) and are used only for requests to reddit.com.

## Can I trust the numbers? (Stats page)

- **Performance** (quantstats): total return, max drawdown, Sharpe/Sortino, profit factor, streaks, monthly returns — as if every tracked signal had been taken at its stored risk — plus a downloadable full HTML report. Needs at least 5 closed signals.
- **Out-of-sample check**: each setup's history split into older years vs the last 3 years vs live tracked signals. The rules were written in 2026, so live tracked signals are the true out-of-sample test.
- **Calibration**: "when the app says X% win rate, does X% win?" Every past trade is scored with only the trades that had already finished (no look-ahead), bucketed, and compared with what happened. Measured on 317 large/mid caps, the setups' universe-wide win rates hold up, but a single symbol's own win rate (e.g. "78% on 9 cases") does **not** predict its next trade — high claims win much less often. Treat small-sample symbol history as noise.

## Does the whole app beat holding SPY? (whole-account test)

On **Stats → Whole-account test**. Rules were written down before each run; everything, failures included, is in
[the new-edges program](docs/superpowers/specs/2026-12-23-new-edges-program.md) (115 strategies and variants tried so far).

| 2017-12 → 2026-11, after costs | A year | Last 3 years | Sharpe above T-bills, older / recent | Worst drop |
|---|---|---|---|---|
| **The account as configured now** | +12.6% | +14.2% | 0.86 / 0.90 | **−21.5%** |
| at double costs | +11.7% | +13.5% | 0.79 / 0.84 | −22.2% |
| SPY, buy and hold | +13.7% | +17.2% | 0.58 / 0.84 | −33.7% |

- **It earns about what SPY earns, with two thirds of the worst drop. It does not earn more**, and in the last 3 years it
  earned less.
- **The lead in Sharpe comes entirely from the 10% in Bitcoin and Ethereum.** Without it the account has SPY's Sharpe or
  a little less, at half the risk. The rule itself (hold a coin only while its last 28 days are up) held up on data it was never tested on:
  Bitcoin 2012–2017 and 388 other coins, dead ones included. How much coins will still rise is what nobody knows: they may never repeat 2020–21.
- **What to expect from your money** (Stats → Your plan): a starting sum and a monthly deposit in 4,000 futures made of whole years of the last forty, next to a simple 60/40, SPY and
  T-bills. A quarter of the past gain is taken away from each, your fee per order is taken off for as many orders as each one needs, coins are left out, before tax. In the middle case SPY ends with more; in a bad one the plan does, with about a third of the drop.
  **Always in SPY** (same card, or Admin → Strategies → Core book) is your own choice between the two: 0 is the tested plan, 100 is plain SPY. More of it has meant more money in the middle case and deeper drops.
- **Every method tested, 136 versions of them,** is listed under *Stats → Which methods work?*, with what it made before and since 2024 and why it is in or out.
- **The trades to place wait for good prices:** if one fund or coin the plan chooses from has no price from the check day, or one that can't be right, the list says so
  instead of asking for wrong trades.
- **The Core book, which holds 90% of the money, also held up on twenty years nobody had tested it on** (1987–2007, older funds of the
  same markets). Over all 40 years, without coins: +8.5% a year with a worst drop of −16.9%, against +8.9% and −30.0% for a plain 60% stocks /
  40% bonds, and +10.7% and −55.2% for US stocks. It protects in bad years and lags in good ones: **since 2018 the 60/40 did better**.
- **Its rules on US stocks alone, 1927–1986** (Kenneth French's data, never looked at before): the volatility rule made as much a year as holding with a far smaller worst
  drop, −52% against −84% in 1927–1956 and −26% against −48% in 1957–1986. The trend rule did as well in the first half and **failed in the second** (+8.0% a year against +10.1%).
  Spread over ten US industries, as the app spreads it over ten funds, it also just missed its test (1957–1986: +11.6% a year against +11.7% for holding, worst drop −32% against −47%).
  **The trend part makes the drops smaller. It doesn't add return.**
- **Correction (2026-12-23): earlier versions of this page were wrong.** They said +17.4% a year. The test used today's coin
  list (dead coins were missing), valued open trades only when they closed, and dropped trades in shares that were delisted.
  Corrected, the same settings made +11.1% a year and +4.0% in the last 3 years.
- **Second correction (2026-12-23):** the test let the Core book correct its weights every day, while the app checks once a week, and skipped small new
  positions the app does buy. It now does what the app does: +12.6% a year instead of +13.0%. As a check, `scripts/order_list_replay.py` sends the same
  years through the code behind *Trades to place*: +12.4% a year, worst drop −21.6%. In the last 3 years the Sharpe is hardly above SPY's (0.90 against 0.84).
- **None of these numbers include a minimum fee per order** (see *What to do today*), currency conversion or tax.
- **A backtest is not a forecast.** Paper-trade first; nothing here can promise a profit.

### Do the signals beat chance?

Every past signal was compared with 20 random other stocks (or coins) bought the **same day** with the same kind of stop and
exit. Result: **no**.

| | Trades | Signal | Random, same day | t |
|---|---|---|---|---|
| Stocks, pullback | 22,377 | +0.075R | +0.102R | −3.7 |
| Stocks, momentum burst | 14,106 | +0.079R | +0.099R | −2.2 |
| Crypto, 52-week high | 323 | +0.594R | +0.337R | +0.8 |
| Crypto, momentum burst | 4,883 | +0.309R | +0.195R | +0.7 |

They made money because the market rose. So they scan and are tracked, without money, and **Stats → Daily signals** keeps
comparing each closed signal with random ones. If a strategy beats chance over at least 100 live signals (t ≥ 2), the app
tells you, and you decide.

### What else was tried and failed

Crypto momentum (it only worked on coins already known to have survived), a 20-coin trend, funding carry, drift after news,
six stock factors (momentum, low volatility…), 1.5× leverage, parking cash in SPY, turn of the month, and intraday momentum
in ten markets (real before costs, gone after them, except in QQQ).

## Live trial: real time, on paper

**Trial** (top menu). Four strategies came closest: each looked good for years, and together they passed the account test,
then failed one of six attempts to break the result. So they get no money. The app trades them for real time's sake instead:
at live prices, the moment their rules decide, for a year.

| | When it decides | What it does |
|---|---|---|
| **Nasdaq intraday** | every half hour, 10:00–15:30 New York | buys QQQ above its usual range, sells short below it; never overnight |
| **Fund rebalancing** | 10 minutes before the close | SPY against IEF, ahead of the funds that must rebalance |
| **Calm markets** | 10 minutes before the close | SVXY while the VIX is below its 3-month level |
| **Bitcoin and Ethereum trend** | after midnight UTC | more of each coin the more of nine trend measures are up |

- **Months nobody had tested** (April to November 2026): together +3.8% (Sharpe 0.47) against SPY's +13.3%, weaker than
  their backtest. The Nasdaq strategy alone made +8.9% (Sharpe 1.21, worst drop −2.4%).
- **Honest by construction:** every trade is saved at the price and minute it happened. A decision missed because the app was
  off stays missed and is counted. It is judged after 12 months, by a rule already written down. Keep the app running in New
  York hours, otherwise most decisions are missed.
- **Real fills:** *Admin → Connections → "Send the live trial's Nasdaq trades"* sends the QQQ trades to your Alpaca **paper**
  account, and the page compares each fill with the price decided on. That strategy earns little per trade, so this number
  decides whether it is real. Off by default.
- Switch the whole trial off in *Admin → Settings → General*.

![Live trial](docs/screenshots/trial.png)

**Real-world trading round (2026-12-23,
[rules and results](docs/superpowers/specs/2026-12-23-real-world-trading-design.md)):**
- **Tamper-proof signal journal:** every signal and every result is saved before it is shown, chained by SHA-256;
  the database refuses edits and deletes. Stats → Daily signals → "Signal journal — intact", with a CSV download.
- **Automatic look-ahead test:** every setup's signals and plans, and every portfolio rule, must be identical whether
  the price history stops on the day or runs on (part of the test suite).
- **Monte Carlo, luck and cost checks:** on the Stats card, recomputed with each whole-account test: shuffled signal
  trades, rolling 3-year windows against SPY, a block bootstrap of the Sharpe lead, and two and three times the costs.
  The go-live checklist still asks that your costs (currency conversion included) stay at 0.1% stocks / 0.2% crypto.
- **Price cap on BUYs** (limit / stop-limit at entry + 0.25R): tested, **not adopted** — gapped trades did better
  than the rest before 2024 (+0.135R) and slightly worse since (−0.046R); available as a setting, off.
- **Tax per market:** separate stock and crypto rates (Settings → Costs) for the after-tax estimate.
- **Crypto cap** (all crypto ≤ a share of capital): tested, **not adopted** by its rule (the worst drop was 0.03
  points larger), available in Settings → Trade plan.
- **Phone alerts** through the free ntfy app (Admin → Connections → Phone alerts, with a test button; each piece of news once, trades you have not confirmed once more two sessions later, alerts from the night in the morning, on Saturday your week next to SPY in percent, a run that is stuck, three days without a backup, and an alert that can't go out is sent later) and a
  **stale-data alarm**: a run whose newest benchmark bar is too old is flagged on Health and pushed to your phone.
- **Price cross-check:** after each run the benchmark's and your open positions' last 5 closes are compared with a
  second, independent source (stocks: Stooq, or Alpaca's free IEX data with your paper keys; crypto: Yahoo vs
  Binance). A gap above 1% (stocks) / 2% (crypto) is flagged on Health and pushed — signals on a wrong price are
  false.
- **The portfolios trade on Alpaca paper too** (Admin → Connections → "Trade the portfolios too"): each new
  rebalance of the Core book and the crypto portfolios goes to your paper account after the run that makes it —
  ETFs as fractional orders, coins as Alpaca crypto orders. Each portfolio trades only its own ledger (never your
  signal positions); a refused order is retried at the next run. So the money the app manages gets real fills.
  If a reply from Alpaca is lost, the next try looks the order up instead of buying twice. Alpaca takes its crypto fee
  out of the coins you buy, so an exit sells what is really there.
- **Go-live checklist** (Stats → Your plan): real money only after 90+ days and 15+ portfolio fills on paper, real slippage
  within your cost setting, a live result above zero, nothing paused by the health check, an intact journal and fresh,
  confirmed data. The criteria were fixed in advance. If you put money on signals, it asks for 30+ closed live signals too.

What the app now does about it:
- **One cash budget:** a BUY is never worth more than your free cash (capital − the portfolios' shares − open
  positions − higher-ranked BUYs today); it is cut, or waits. Free cash is on the Positions page.
- **Health check / kill switch:** after 30 closed live trades, a signal strategy whose live average is below 0 and more
  than 2 standard errors under its backtest pauses its BUYs (per market) until it recovers; portfolios get a warning
  after 6 months behind with a deeper drop than ever tested.
- **Your real costs:** currency conversion and a fixed fee per order (Settings → Costs) — in every simulation, and on
  each BUY's plan in money; an after-tax estimate of the account value.
- **Paper fills:** filled Alpaca paper orders become positions automatically (and close on their stop/target), with
  the slippage measured against the plan.
- Re-run everything on your own data:

```bash
cd backend && uv run python scripts/account_lab.py --stocks <member bars> --crypto <bars> --etfs <etf bars> --members sp_500_historical_components.csv --cache trades.pkl --json app/research/account_test.json
```

## Strategies

Each strategy has **its own settings** in **Admin → Strategies**: a card with its switches, what it does, our test result and
a **Settings** drawer holding only its settings. If your split differs from the tested one, the page says so and
**Use the tested split** puts it back.
- **How settings stay separate:** while the engine works on a strategy, it reads that strategy's own settings first
  (`strategies.<id>` in `defaults.yaml`). Nothing one strategy sets reaches another.
- **Limits per strategy:** a strategy's BUY limits count only its own positions and BUYs. A stock is still never bought
  twice.
- **Design and checks:** [docs/superpowers/specs/2026-12-10-strategies-design.md](docs/superpowers/specs/2026-12-10-strategies-design.md)
  and [2026-12-11-vol-brake-crypto-trend-design.md](docs/superpowers/specs/2026-12-11-vol-brake-crypto-trend-design.md).

| Strategy | Kind | Default | What our tests say (after costs) |
|---|---|---|---|
| **Core book** | portfolio | **90% of capital**, checked weekly. 62.5% trend: SPY, EFA, EEM, TLT, IEF, GLD, DBC, VNQ, BTC, ETH, each held more the more of its 1, 3, 6 and 12-month returns are positive and the calmer it is, aimed at 12% volatility. 37.5% US stocks: SPY cut back when volatile, halved below its 200-day average. Idle money in T-bills (BIL) | worst fall since 2007 −17% against −55% for SPY; on its own it earns less than SPY |
| **Fast crypto trend** | portfolio | **10% of capital**, equal shares of BTC and ETH, each held only while its 28-day return is positive, checked weekly | Sharpe above T-bills 1.31 / 0.79 (older / recent); still fell −74.5% once, so it stays small |
| **Trend pullback**, **52-week high breakout**, **Momentum burst** | daily signals | watch only | no better than random stocks bought the same day |
| **Momentum portfolio** | portfolio | off | behind simply holding everything it chooses from, once dead coins and past index members are counted |

- **Volatility brake on the momentum portfolio** (Barroso & Santa-Clara 2015): at each rebalance the picks are scaled
  so the basket's last-6-months volatility stays under a target; the rest is cash, never above 100%. Crypto: **on**,
  target 60% a year (our check: worst fall −77% → −60%, Sharpe slightly higher in both periods). Stocks: **off** (at
  16% it halved the worst fall, −51% → −26%, but gave up too much return in the older years). When it acts, the
  momentum card says "Volatility brake: holding X% of the budget". Set per market in the momentum portfolio's drawer.
- **Live tracking (the honest record):**
  - After each run, every portfolio's decision for its last completed rebalance period is saved once, dated the day
    the app made it, and **never rewritten**, not even after a settings change.
  - It's marked to market as if bought at the next close after that day, so no past price goes in, next to its
    benchmark (SPY, BTC, or equal-weight buy & hold for the fast crypto trend).
  - Each portfolio card shows "Live since …: +x% vs SPY +y%".
- **Stats → Your portfolios, live** and **Stats → Daily signals → Signal strategies, live:** every strategy side by side.
  - Daily signals: their automatically tracked trades in R (closed/open, win rate, R per trade, total R, worst run)
    plus your own closed positions for that strategy.
  - Portfolios: their live return next to the benchmark, with a small chart.
  - Each gets a verdict only once there is enough to judge: 20 closed trades, or 3 months for a portfolio. Until then
    it says "Too early to judge".
- **On Today:** the momentum, Core book and fast crypto trend cards show what to hold, in money and units, with the next rebalance date.
  "Your plan for today" says when a rebalance is due.
- **Daily downloads:** the Core book's ETFs are downloaded with the daily stocks run, but never scanned for signals.
- **Removed:** VCP, the news gap, the shorts, break & retest, the oversold bounce and the crypto core trend (BTC/ETH are
  now in the Core book). The multi-asset trend gave way to the Core book on 2026-12-23. Their old signals keep their names in the history.

## Easier daily use

- **Positions → Account value (top of *My positions*):** your account as it stands — starting capital + profit of positions you sold +
  open profit of positions you hold, priced at the last stored close. The curve shows it day by day since your first recorded
  buy (1M / 3M / 1Y / All; point at it to read a day), with the starting capital as a dashed line. Below: open profit,
  realised profit, the change since you started, and open risk (what you lose if every stop is hit). It counts only the
  positions you record on *Positions*, so it is as accurate as they are. API: `GET /api/account/equity`.
  **Why is it up or down?** Open **What moved it** under it (each symbol jumps to its position below): it writes the value out
  (`value = starting capital + profit from positions you sold + open profit at the last close`) and lists every
  position with what it added on the last price day and since you bought it, biggest movers first. The value only
  changes when a recorded position's price changes (after each daily run), when you record a buy or a sale, or when
  you change your capital.

  ![What moved it](docs/screenshots/hero-what-moved.png)
- **Light or dark:** the sun/moon button in the header. The choice is kept in this browser; until you pick one the app follows
  your system setting.

  ![Today, dark](docs/screenshots/today-dark.png)
  ![Today, light](docs/screenshots/today-light.png)

- **Full names next to tickers:** for example "ATRC (AtriCure, Inc.)" on the signal page, and under the ticker on Today,
  Positions and Stats. Names come from TradingView (stocks) and CoinGecko (coins), are saved after each run for that
  day's signals, and are looked up once the first time an older signal page opens.

- **Today → "Your plan for today":** a few lines on top — what to sell, what to buy (or short), which market is paused,
  and when a portfolio rebalances — each linked to its details.
- **Admin → Account → Risk profile:** Careful / Normal / Bold set risk per trade, the open-risk limit and the number of
  positions of **each** signal strategy in one click (the values are per strategy; they never share a budget):

  It is hidden while no signal strategy has money, because it would change nothing.
- **Admin → Advanced settings:** the single numbers (and everything advanced) stay here, with a search box and a "Changed only"
  filter.

## Portfolio risk

Positions shows how much your open positions swing together (yearly, as a share of capital), each position's share of
that risk, and a warning when one of today's BUYs moves almost in step with something you hold (correlation ≥ 0.8).
It uses PyPortfolioOpt's Ledoit-Wolf covariance over the last ~6 months. It only informs; position sizes are
unchanged. Two portfolio rules were tested as a real 10-year portfolio and **not adopted**
([results](docs/research/2026-12-05-portfolio-risk.md)):
- **Skipping such BUYs:** better recently, worse in the older years.
- **Half size during a 10R drawdown:** smaller drops, but 44% less profit in the older years.

## Extra crypto sources (ccxt)

Crypto prices fall back from Binance and its mirror to OKX, Kraken and Coinbase (through ccxt), then Yahoo. Funding
falls back from Binance and OKX to Gate. The same rate-limit breaker and run summary cover them.

## Stock core trend (tested, not adopted)

The same trend rule on SPY/QQQ against T-bills (2008–2026) cut the worst drop from −50% to −17%. But it earned
+7.9%/yr against +13.7%/yr for holding, and in the last 3 years its Sharpe was lower, so it is not in the app
([results](docs/research/2026-12-05-stock-core-trend.md)).

## Crypto in a Risk-off market

When the crypto (or stock) regime is Risk-off, the app doesn't buy, and Today says so: the market card's Details button gets a dot, and opening it shows "Crypto longs paused" + how
many setups were held back, with a button to see them. This was measured on crypto
([results](docs/research/2026-12-04-crypto-short-term.md)):
- **The block helps.** Longs bought in Risk-off earned −0.01R per trade over the last 3 years, against +0.26R
  otherwise.
- **Short-term alternatives lost money after costs:** a 5-day oversold bounce, and breakdown / failed-rally shorts
  with a 10-day exit. They stay off.
- Buying resumes on its own when the regime score is back above 40.

## Alpaca paper trading (optional)

Sends the stock BUYs as real orders to your free Alpaca **paper** account: real fills and slippage, no real money.
- **Setup:** create a free account at alpaca.markets and open Paper Trading. Generate an API key there and paste the
  key ID and secret into Admin → Connections, then switch it on.
  - The secret is stored in this app's database, is never shown again and is sent only to Alpaca.
  - The app can only reach `paper-api.alpaca.markets`, never a live account.
- **What is sent:** today's stock BUYs after the portfolio limits (the same sizes as the Today page), in whole
  shares, as bracket orders: market at the open or buy stop at the entry, plus the plan's stop and 2R target.
  - The stop and the target stay at Alpaca until one of them fills. An entry counts for the next session only, like the signal:
    what didn't fill in it is cancelled at the following stocks run.
  - Each signal is sent once. Shorts and crypto are not sent.
  - The app's trailing exit modes are not mirrored at Alpaca: the bracket uses the stop and the 2R target.
- **The portfolios too:** switch on "Trade the portfolios too"; they hold the money, so without it little happens at Alpaca.
- **When:** with the button in Admin → Alpaca, or automatically after each stocks run ("Send automatically").
- **Admin → Alpaca** shows the paper account (equity, cash, buying power), its positions, recent orders and what this
  app sent.

## Crypto Pro (separate app)

**Crypto Pro** (top menu) is a separate short-term crypto simulator: 1–15 minute charts, simulated leveraged
futures, paper trades only. It shares nothing with the main signal engine — no tables, settings or code paths.
- **Bots:** Crypto Pro runs any number of separate bots. Each has its own balance, settings, admin panel,
  trades and stats, and bots never touch each other. There are none on a fresh install.
  - **Create:** Crypto Pro → **+ New bot** → name → preset (**Slow trend, no leverage**, **Default**, or **Gold MA 20/60**), or copy another
    bot's settings. Every new bot starts with a fresh paper account.
  - **Manage:** rename, pause/resume or delete a bot from its page. **All bots** compares them: return next to
    holding the same coin since the bot started, balance, position, trades, win rate vs break-even, P&L and drawdown.
  - **Upgrading:** the single Crypto Pro from before bots became a bot named "Crypto Pro", with all its trades.
- **The app:** runs in its own frame from `frontend/public/crypto-pro/index.html?bot=<id>`, with its own API paths
  (`/api/pro/bots/<id>/...`) and its own browser storage per bot. Crypto prices come from Binance/Bybit straight
  from your browser.
- **Gold (XAU/USD spot):** "Gold / USD (spot)" in the coin list, 15-minute candles only.
  - **Live price:** Swissquote's free public spot quotes (no account), read by the app's server while a gold bot
    asks for data. The price shows as unavailable while the gold market is closed, so nothing trades on a stale
    weekend price.
  - **Candles:** the server builds 15-minute candles from those quotes. The warm-up (MA 60 needs 15 hours) and any
    gaps are filled from COMEX gold futures (Yahoo `GC=F`), shifted by the current spot−futures gap. Spot candles
    are never replaced.
- **Strategies (Admin → Signals → Strategy):**
  - **Indicator score** (default).
  - **MA crossover:** fast SMA above slow SMA → long, below → short, decided on closed candles only. It's always in
    the market and reverses when the averages cross. After you close a position by hand, it re-enters at the next
    candle close.
  - **Sizing and costs:** "Fixed size in units" (e.g. 10 oz = 0.1 lot) and swap per unit per night, charged at
    17:00 New York, Mon–Fri, triple on Wednesday.
- **Slow trend preset:** daily candles, holds the coin while its 10-day average is above the 50-day one, long only, no leverage. Tested once, by a rule
  written beforehand (`backend/scripts/crypto_pro_slow_lab.py`): ahead of holding Bitcoin and Ether after costs, with smaller falls, but still −71% at worst.
- **Gold MA 20/60 preset:** XAU/USD 15m, SMA 20/60 crossover, no stop loss, no take profit, 10 oz, 10× leverage,
  $10,000 start, spread + commission as fees, swap −$0.50 / −$0.10 per oz per night.
  - The rules come from a social-media clip. Our pre-registered check
    (`docs/superpowers/specs/2026-12-07-gold-ma-crossover-check-design.md`) does **not** support it: on 70 days of
    gold futures it made +$5,032 with 0.1 lot, but the first half lost $1,956. Paper trading only.
- **Its own database:** `data/crypto_pro.db`, through its own API (`/api/pro/...`). A small bridge added to the HTML
  copies the app's own saves (settings, simulation, signals) there. Every closed trade, partial close and signal is
  archived permanently, even after the app trims its history to 300 or the browser is cleared. A new browser or
  device starts from the last saved state.
- **Saved trades tab:** all archived trades with win rate, total P&L and worst run.
- **Stats tab:** answers "is it making money?". It compares the win rate with the win rate this payoff needs to break
  even, and shows fees, average R and profit factor. It then splits the trades by coin, side, time of day (Bucharest),
  exit reason, signal confidence, market regime at entry and how the trade opened. Groups under 20 trades are greyed
  out as too few to judge. Each trade saves its signal confidence, the regime and the amount it risked, so trades
  closed before this feature appear as "unknown" in those groups.
- **Market regime filter (Admin → Signals, off by default):** reads the main app's daily crypto regime, read-only.
  - "No longs in Risk-off" blocks auto-trade longs when the main app says crypto entries are "no", the same rule the
    main app uses for its own longs.
  - "…and no shorts in Risk-on" also blocks shorts when the regime is Risk-on.
  - A missing regime, or one more than 4 days old, blocks nothing, and the page says so.
- **Multi-coin scan (Admin → Signals, off by default):** analyses every chosen coin on the same timeframe.
  - Every signal is recorded, but only the strongest one that passes the filters is traded, ranked by |score| ×
    confidence. Still one position at a time.
  - A scan table shows each coin's signal and why it wasn't traded; click a coin to show it.
  - More signals only help if the stats show an edge.
- **Always on (24/7):** a second Docker service, `crypto-pro-brain`, runs **every enabled bot** in one headless
  browser, one tab per bot (folder `brain/`), so they trade even when nobody has them open. New, paused and deleted
  bots are picked up within 30 seconds.
  - **Heartbeat:** the brain reports every 15 seconds; a watchdog reloads it if it goes quiet and restarts its
    browser if it dies.
  - **Viewer mode:** opening Crypto Pro while the brain runs shows its live state (green banner). That page never
    trades on its own. Your changes reach the brain within a few seconds: settings, manual trades, stops,
    coin/timeframe, pause.
  - **Fallback:** if the brain stops, the page in your browser takes over trading again by itself.
  - **Status:** the Crypto Pro page shows whether the brain is running and what it trades.
  - **To turn it off:** remove the `crypto-pro-brain` service from `docker-compose.yml`; Crypto Pro then runs only
    while it is open in a browser.
  - **Resources:** the brain container is ~400 MB (Node + Chromium). It uses ~200–300 MB of RAM plus ~100–150 MB
    per extra bot.
- **On/off switch:** Admin → Advanced settings → *Crypto Pro* → **Crypto Pro enabled**. Off hides Crypto Pro from
  the menu and stops it trading everywhere: the brain closes its browser and idles, and open pages show "switched
  off". Its database, trades and settings are kept. An open position stays as it is and its SL/TP aren't watched
  while off. Switching back on resumes within about 30 seconds.
- **The default rules lose, tested.** `backend/scripts/crypto_pro_lab.py` replays the page's own code on every minute from January
  2024 to November 2026 for six coins (127,636 trades). The average trade loses 0.11% of the position after costs, which at 40× is 4% of
  the balance; a typical $1,000 is halved within a day. Without costs it makes +0.003%, so there is no edge under the fees either, and
  1, 3 and 15 minute candles say the same. The page shows this before you create a bot. It is a simulator to learn with, not a plan for
  real money.

## Daily runs: rate limits and backups

- **Already up to date → no download.** A symbol whose stored prices already include the session is not requested
  again, so a re-run or an hourly catch-up finishes in seconds.
- **Forgotten days are rebuilt.** Yahoo sometimes lists yesterday without a price for hours. That day is then built from its
  half-hour bars and replaced by the official bar later.
- **Automatic switch to the backup.** After 5 rate-limit, refusal or server errors in a row, a source is skipped for
  2 minutes and requests go straight to the backup (Stooq for stocks, the Binance mirror/Yahoo for crypto). A missing
  symbol (404, no data) never counts.
- **Smarter retries:** the server's Retry-After is respected (at most 10 s), with jitter so workers don't retry
  together. Yahoo retries once before handing over to Stooq.
- **Retry pass:** symbols that still failed — or came back without the session's bar (a backup that hasn't
  published yet) — are tried once more, after waiting for a paused source to come back (at most ~2 minutes).
- **Automatic re-run:** if more than 10% of symbols were skipped, the hourly catch-up runs the session again (up to
  3 runs per session); re-runs only download what is still missing.
- **Run summary** (Admin → Runs, click a run):
  - how many symbols came from each source;
  - how many were retried, and how long the downloads took;
  - every skipped symbol with its reason, e.g. "all sources failed — yahoo: HTTPError 429; stooq: timeout".

## Backups

Once a day (and with *Admin → Health → Back up now*) the app saves your trades, settings, signals, the live trial and the Crypto Pro bots to
`data/backups/`, about 1 MB each: the last 14 days, one a month for a year. Prices are left out, since the next run downloads them again. The
Alpaca and Reddit secrets are left out too, so the file is safe to keep elsewhere. **Download one now and then to another device:** a copy on
the same disk doesn't help when the disk breaks. *Restore from a file* puts everything back, on the same machine or on a new one; the state before it is saved
first, and the secrets stored now stay.

**If the database is damaged** (a broken disk, a power cut), the app doesn't start and its log says so, with the file's name
(`trading.db`, or `crypto_pro.db` for the bots). Then:

1. In the data folder rename that file, for example to `trading.damaged.db`, and delete the files of the same name ending in `-wal` and `-shm`.
2. Start the app. What was in that file is empty now; for `trading.db` that includes the password.
3. *Admin → Health → Backups* lists the daily files: download the newest one from before the damage, then choose it under *Restore from a file*. Enter the Alpaca and Reddit
   keys and the password again, since backups leave them out.

A damaged database is never backed up over the good copies. A damaged price file is simply downloaded again.

## Password (optional)

The app has no login: anyone on your network can open it. If others share the network, or the app is reachable from outside, set a password under
*Admin → Connections → Password*. Every page then asks for it once per device, for 90 days; five wrong tries mean a wait of five minutes. The Crypto Pro
brain keeps running with its own key (`data/brain/token`, mounted read-only in `docker-compose.yml`), which opens Crypto Pro and nothing else.
With or without a password, a button press that comes from another website is refused; a reverse proxy must pass the `Host` header on (most do).
Put HTTPS in front of the app (a reverse proxy, or a VPN such as Tailscale) before you open it to the internet: without it the password travels in clear.

Forgotten? On the server, then restart the app:

```bash
docker compose exec trading python -m app.access remove
```

## Data quality

Every run checks each symbol's price bars before using them (pandera): zero/negative prices, high/low outside the open–close range, duplicate dates, negative volume (recent problems skip the symbol for that run), plus warnings for suspicious daily moves and stale data. **Admin → Data quality** lists what the last run found.

## Strategy lab: exits, odds, shorts

`backend/scripts/strategy_lab.py` replays every setup for each variant and judges it on older years vs the last 3
years, with an adoption rule fixed before looking at results. On 317 stocks / 10 years
([results](docs/research/2026-12-04-strategy-lab.md)):

- **Exit rule now: sell half at 2R, move the stop to entry, sell the rest on a close below EMA20** (max 40 days).
  Expectancy rose in both periods (+0.085R → +0.128R older, +0.128R → +0.175R recent). The plan, history, tracking and
  SELL alerts all follow it ("SELL HALF … move the stop to entry", then "SELL the rest — close below EMA20"). Other
  rules (fixed 2R, EMA20 trail, chandelier) are set per strategy in **Admin → Strategies → Settings → Exits**.
- **Odds shrinkage on (k = 40):** a stock's own short history is blended with the setup's universe history — 9 cases
  count about 18%. Calibration error dropped.
- **Market-state gate:** tested, not adopted (it skipped good trades). Opt-in setting.
- **Short signals and the news-gap setup** were removed on 2026-12-10: the shorts lost money in every test (no better
  than shorting at random on this data), and the news gap had too few recent cases.

Universe statistics recompute automatically whenever a rule that affects them changes (only those rules: risk
sizes and warning thresholds don't trigger it). Note: signals still being tracked are re-checked with the current exit
settings (time limit, trailing distance, costs), so changing those in Admin also changes how open tracked signals end.

## Does the score predict results? (score lab) · Crypto measured separately

`backend/scripts/score_lab.py` rebuilds every historical trade's score parts as of its signal date. It then checks what
actually predicts results, and changes weights only by a rule fixed in advance
([results](docs/research/2026-12-04-score-and-crypto.md)):

- **Stocks: the score does not rank signals well.** Score ≥ 70 trades did no better than 50–69 (recent: +0.12R vs
  +0.19R). Past history even predicted backwards (best-looking history → worst trades). The fitted weights failed the
  out-of-sample test, so the stock weights are unchanged. Treat the score as a filter, not a ranking: the edge comes
  from the setups and the exit rule.
- **Crypto: no part of the score ranks trades reliably either.** Its fitted weights also failed the test, so crypto
  keeps the same weights. They are a separate setting now, so changing the stock weights does not change crypto.
- **Crypto exit rule is now `trail_ema20`** (sell on a close below EMA20, `crypto_overrides`, editable in Admin →
  Settings → Plan → "Exit rule (crypto)"). It beat the other exits in both periods (recent +0.21R vs +0.08R). Stocks
  keep their exit rule.
- Weights in Settings must add up to at least the Confirmed threshold, otherwise nothing could ever be Confirmed.

Re-run on your own data:

```bash
cd backend && uv run python scripts/score_lab.py --bars ../data/bars --market stocks
```

```bash
cd backend && uv run python scripts/strategy_lab.py --bars ../data/bars --market crypto
```

Robustness checks use vectorbt, which is installed only for research (not in the app image):

```bash
cd backend && uv run --group research python scripts/robustness_lab.py --bars ../data/bars
```

## Optional pullback filters

**Admin → Strategies → Trend pullback → Settings → Entry rules** has three optional pullback rules, off by default: maximum depth below the 20-day
high (%), maximum depth in ATR, and close above SMA20. Measured over 317 large/mid caps and 10 years they did not
clearly improve results. Close > SMA20 was slightly worse, and depth ≤ 2.5 ATR was marginally better but halved the
number of trades. See [docs/research/2026-12-03-pullback-rules.md](docs/research/2026-12-03-pullback-rules.md). Re-run
the comparison on your own cache with `cd backend && uv run python scripts/compare_rules.py --bars ../data/bars`.

## Admin page

**Admin** (top menu) has five sections in a menu on the left (a row at the top on a phone):
- **Account** (opens first) — capital, watchlists, the one-click risk profile and your catalyst calendar.
- **Strategies** — every strategy's switch, test result and its own settings drawer (see *Strategies*).
- **Settings** — the rules every strategy shares, in folding groups (each says what it changes and how many of its
  settings you changed): General (schedule, universe), Signals: scoring & history, Trade plan, Costs, Data quality,
  News & sentiment. Search and "Changed only" open the matching groups. "Reset all" resets these and leaves every
  strategy's own settings alone; each setting has its own reset. Settings live in the database, so they survive image
  rebuilds. Changing setup/plan/cost settings recomputes the universe statistics on the next run.
- **Connections** — Alpaca paper trading (how to start, account status, the switch and keys), the optional Reddit key
  and the Crypto Pro on/off switch.
- **Health** — is the app working? The latest stocks and crypto run, data sources and the next run at the top (the
  menu shows an amber dot when a run failed or a source is failing); then every run with its summary ("View logs" opens
  that run's logs in a side panel, "All logs" every log line, filterable, with error details and export), data
  sources, data quality, storage, the schedule and the "Recompute universe stats" button.

Old links such as `/admin?tab=logs` still open the right section.

![Admin → Settings](docs/screenshots/admin-settings.png)
![Admin → Health](docs/screenshots/admin-health.png)

Without a password (Admin → Connections) anyone on your network can open it. Even with one, keep it on your home network or behind a VPN.

## Data sources (free, unofficial)

| Data | Primary | Fallback |
|---|---|---|
| Stock candles | Yahoo Finance | Stooq |
| Crypto candles | Binance | Binance mirror (data-api.binance.vision) → Yahoo |
| Stock list | TradingView scanner | saved list in `backend/app/data/us_static_universe.csv` |
| Crypto list | CoinGecko (top 100, no stablecoins) | symbols already downloaded |
| Breadth / uptrend ratio | TraderMonty public CSVs | — (component missing, confidence drops) |
| VIX | CBOE | Yahoo (^VIX) → FRED |
| BTC dominance | CoinGecko | — (builds up daily) |
| Funding | Binance Futures | OKX |
| Exchange rates (your own currency) | European Central Bank, through frankfurter.dev | Yahoo |
| News | Yahoo Finance RSS | Google News RSS (also dated search for big moves, 30-day dilution search) |
| Insider trades, short interest, SEC filing list | Nasdaq | — (shown as unavailable; filings fall back to the headline check) |
| Intraday (VWAP) | Yahoo 5-minute bars | — |
| Live prices (trades to place, live trial) | Yahoo (seconds old; the VIX 15 minutes) | Binance for coins |

Sources are unofficial and can change or block requests. Their status is in **Admin → Sources**.
If a regime component is missing, the score is computed from the rest and confidence drops
(with low confidence, entries are at most "reduced").

## Configuration

- Capital and watchlists: **Admin → Account**. Risk per trade, limits and exits: per strategy in **Admin → Strategies**.
- Advanced thresholds: **Admin → Advanced settings** (defaults live in `backend/app/defaults.yaml`).
- Environment variables: `TV2_DATA_DIR` (data folder), `TV2_STATIC_DIR` (built frontend),
  `TV2_UNIVERSE_LIMIT` (cap the universe, overrides the setting), `TV2_DEMO=1` (demo banner),
  `TV2_VERSION` (shown in Admin → System; also a Docker build arg).

## Tests

```bash
make test
```

Crypto Pro page tests: they start the real app on port 8013 with an empty data folder and no scheduler, and feed
the page fake market data, so no exchange is contacted. They cover:
- the multi-coin scan with the regime filter;
- the MA crossover;
- swap;
- viewer mode never trading;
- bots staying separate;
- the stopped states (switched off, paused, deleted, no bot);
- gold.

```bash
cd frontend && npm run e2e
```

The first time on a new machine, install the browser with `npx playwright install chromium`.

## Layout

```
backend/   FastAPI, signal engine (providers, store, engine, db, logs, scheduler, api, admin_api)
frontend/  React + TypeScript + Tailwind, lightweight-charts and Recharts
docs/      designs and implementation plans
```

Credits for the open-source projects used: [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
