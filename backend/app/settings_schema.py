"""Editable advanced settings: schema, current values and validation of overrides."""
from __future__ import annotations

import re
from dataclasses import asdict, dataclass
from typing import Any, Literal

from app.config import _lookup, apply_overrides, load_defaults
from app.providers.fx import CURRENCIES


@dataclass(frozen=True)
class Field:
    key: str
    group: str
    label: str
    help: str
    type: Literal["int", "float", "bool", "time", "choice", "text"]
    min: float | None = None
    max: float | None = None
    unit: str = ""
    choices: tuple[str, ...] = ()
    secret: bool = False  # never sent back to the browser; an empty value on save keeps the stored one
    strategy: str = ""    # set: the field belongs to one strategy and is shown only in that strategy's drawer
    section: str = ""     # the drawer section (Strategy, Entry rules, Risk & size, Exits, Portfolio)


F = Field

EXIT_HELP = ("fixed = stop / 2R target / time limit; partial_trail = sell half at 2R, stop to entry, rest on a close "
             "below EMA20; trail_ema20 = exit on a close below EMA20; chandelier = trailing stop N ATR below the "
             "highest high.")
EXITS = ("fixed", "partial_trail", "trail_ema20", "chandelier")


def signal_strategy(sid: str, name: str, entry: list[Field]) -> list[Field]:
    """A daily signal strategy's own settings (design 2026-12-10): read only while the engine works on it."""
    p, own = f"strategies.{sid}", {"group": name, "strategy": sid}
    return [
        F(f"{p}.enabled", name, "On", f"Scan for {name} signals.", "bool", strategy=sid, section="Strategy"),
        F(f"{p}.money", name, "Put money on it", "Off: its signals are shown and tracked, but never become a BUY. All three are off since 2026-12-23: over 36,000 past stock trades they did worse than random stocks bought the same day, and on crypto the difference could be luck. The live comparison is on the Stats page. The portfolios hold all the capital, so lower the Core book's share too if you switch this on.", "bool", strategy=sid, section="Strategy"),
        F(f"{p}.markets.stocks", name, "US stocks", "Look for this setup on stocks.", "bool", strategy=sid, section="Strategy"),
        F(f"{p}.markets.crypto", name, "Crypto", "Look for this setup on crypto.", "bool", strategy=sid, section="Strategy"),
        *[Field(**{**asdict(f), **own, "section": "Entry rules"}) for f in entry],
        F(f"{p}.risk.per_trade_pct", name, "Risk per trade", "Money lost if the stop is hit, as % of capital.", "float", 0.1, 3, "%", strategy=sid, section="Risk & size"),
        F(f"{p}.risk.max_open_risk_pct", name, "Maximum open risk", "This strategy's open positions together risk at most this % of capital; its new BUYs are resized or wait. Other strategies don't count.", "float", 0.5, 15, "%", strategy=sid, section="Risk & size"),
        F(f"{p}.risk.max_positions", name, "Maximum positions", "This strategy's new BUYs wait when it holds this many positions.", "int", 1, 20, strategy=sid, section="Risk & size"),
        F(f"{p}.risk.max_per_sector", name, "Maximum per sector", "Crypto counts as one sector.", "int", 1, 10, strategy=sid, section="Risk & size"),
        F(f"{p}.health.pause", name, "Health check can pause it", "After 30+ closed live trades, new BUYs wait while its live average is below 0 and more than 2 standard errors under its backtest. Lifts by itself when results recover.", "bool", strategy=sid, section="Health check"),
        F(f"{p}.earnings.skip_days", name, "Skip before earnings", "No new stock BUY when the company reports within this many trading days (today included): a report gap can jump over the stop. 0 = off.", "int", 0, 20, "days", strategy=sid, section="Earnings guard"),
        F(f"{p}.earnings.half_days", name, "Half size before earnings", "Half the size when the report falls within this many trading days, so you would likely still hold it then. 0 = off.", "int", 0, 40, "days", strategy=sid, section="Earnings guard"),
        F(f"{p}.plan.exit_mode", name, "Exit rule — stocks", EXIT_HELP, "choice", choices=EXITS, strategy=sid, section="Exits"),
        F(f"{p}.crypto.plan.exit_mode", name, "Exit rule — crypto", EXIT_HELP, "choice", choices=EXITS, strategy=sid, section="Exits"),
        F(f"{p}.plan.trail_max_bars", name, "Maximum holding (trailing exits)", "Trailing exit rules close the trade after this many bars.", "int", 5, 120, "bars", strategy=sid, section="Exits"),
        F(f"{p}.plan.chandelier_atr", name, "Chandelier distance", "Trailing stop distance below the highest high, in ATR(14).", "float", 1, 6, "ATR", strategy=sid, section="Exits"),
    ]


def momentum_portfolio() -> list[Field]:
    sid, name, p = "momentum_portfolio", "Momentum portfolio", "strategies.momentum_portfolio"
    out = [F(f"{p}.enabled", name, "On", "Show what the momentum portfolio holds and when it rebalances.", "bool", strategy=sid, section="Strategy"),
           F(f"{p}.markets.stocks", name, "US stocks", "Run a stock momentum portfolio.", "bool", strategy=sid, section="Strategy"),
           F(f"{p}.markets.crypto", name, "Crypto", "Run a crypto momentum portfolio.", "bool", strategy=sid, section="Strategy")]
    for m, label in (("stocks", "stocks"), ("crypto", "crypto")):
        sec = f"Portfolio — {label}"
        out += [F(f"{p}.{m}.capital_pct", name, "Capital share", "Part of your capital this portfolio uses (separate from the other strategies).", "float", 0, 100, "%", strategy=sid, section=sec),
                F(f"{p}.{m}.holdings", name, "Holdings", "How many of the strongest symbols it holds, equal weight.", "int", 1, 50, strategy=sid, section=sec),
                F(f"{p}.{m}.hold_buffer", name, "Hold buffer", "A holding is sold only once it falls this many places below the last one held; fewer trades for a small change in rank. 0 = off.", "int", 0, 50, strategy=sid, section=sec),
                F(f"{p}.{m}.lookback_days", name, "Momentum lookback", "Rank by the return over this many trading days (stocks 252 ≈ 12 months; crypto 28 ≈ 4 weeks).", "int", 5, 504, "days", strategy=sid, section=sec),
                F(f"{p}.{m}.skip_days", name, "Skip the last", "Leave out the most recent days of the return (stocks: the last month, a known reversal effect).", "int", 0, 63, "days", strategy=sid, section=sec),
                F(f"{p}.{m}.rebalance", name, "Rebalance", "When the holdings are refreshed.", "choice", choices=("monthly", "weekly"), strategy=sid, section=sec),
                F(f"{p}.{m}.market_filter", name, "Market filter", f"Hold cash while {'SPY' if m == 'stocks' else 'BTC'} is below its 200-day average (guards against momentum crashes).", "bool", strategy=sid, section=sec),
                F(f"{p}.{m}.min_price", name, "Minimum price", "Skip symbols priced below this.", "float", 0, 1000, "$", strategy=sid, section=sec),
                F(f"{p}.{m}.vol_target_pct", name, "Volatility brake", f"Hold less (the rest in cash) when the basket's recent volatility is above this, a year. 0 = off. Our check: {'16% did not pass (lower Sharpe in the older years), so off' if m == 'stocks' else '60% passed (worst fall −77% → −60%), so on'}.", "float", 0, 200, "%", strategy=sid, section=sec),
                F(f"{p}.{m}.vol_lookback_days", name, "Volatility measured over", "Days of the basket's daily returns used for the brake (126 ≈ 6 months).", "int", 20, 252, "days", strategy=sid, section=sec)]
    return out


def crypto_trend() -> list[Field]:
    sid, name, p = "crypto_trend", "Fast crypto trend", "strategies.crypto_trend"
    return [F(f"{p}.enabled", name, "On", "Show what the fast crypto trend holds and when it is checked.", "bool", strategy=sid, section="Strategy"),
            F(f"{p}.capital_pct", name, "Capital share", "Part of your capital this portfolio uses, split equally over the coins (separate from the other strategies).", "float", 0, 100, "%", strategy=sid, section="Portfolio"),
            F(f"{p}.lookback_days", name, "Trend lookback", "A coin is held while its return over this many days is positive (tested: 28 passed; 56 also beat buy-and-hold; 14 lost money recently).", "int", 7, 120, "days", strategy=sid, section="Portfolio"),
            F(f"{p}.assets.BTC", name, "Bitcoin", "Include BTC.", "bool", strategy=sid, section="Coins"),
            F(f"{p}.assets.ETH", name, "Ethereum", "Include ETH.", "bool", strategy=sid, section="Coins")]


def core_book() -> list[Field]:
    sid, name, p = "core_book", "Core book", "strategies.core_book"
    return [F(f"{p}.enabled", name, "On", "Show what the Core book holds and when it is checked.", "bool", strategy=sid, section="Strategy"),
            F(f"{p}.capital_pct", name, "Capital share", "Part of your capital this portfolio uses. What it does not invest sits in T-bills (BIL). Tested in the whole account: 80% beat 40% and 60%; the last 10% came from the signals when they lost their money.", "float", 0, 100, "%", strategy=sid, section="Portfolio"),
            F(f"{p}.rules", name, "What it follows", "trend = the tested plan: ten markets, checked weekly. simple = 60% US stocks and 40% medium US bonds, traded only when the split is off by 10 points, about one order a year. With a fee per order the simple mix has been the better choice, and it can fall twice as deep: 30% in 2007 to 2009, the plan 12%. With simple, the two settings below that change the plan do nothing.", "choice", choices=("trend", "simple"), strategy=sid, section="Strategy"),
            F(f"{p}.market_pct", name, "Always in SPY", "Part of this book that stays in US stocks whatever the rules say. 0 is the tested plan. More of it has meant more money in the middle case and much deeper drops: Stats, \"What to expect from your money\", shows both for your amount.", "float", 0, 100, "%", strategy=sid, section="Portfolio"),
            F(f"{p}.band_pct", name, "Smallest change to trade", "A fund is only bought or sold when its share of the book has to change by at least this much (leaving a fund always happens). At 2.5 the book asks for about 213 orders a year, at 5 for 125, at 10 for 72. Before fees 10 did worse over 40 years, but with a minimum fee per order and a small account it leaves you more. Set your fee under Costs and the page Today says what it costs you.", "float", 1, 15, "%", strategy=sid, section="Portfolio")]


SCHEMA: list[Field] = [
    F("schedule.stocks", "General", "Stocks run time", "Daily run after the US close (New York time, Mon–Fri trading days).", "time", unit="New York"),
    F("schedule.crypto", "General", "Crypto run time", "Daily run after the daily candle closes.", "time", unit="UTC"),
    F("trial.enabled", "General", "Live trial", "Trades four promising strategies in real time on paper, at the minutes their rules ask for, and keeps their record on the Trial page. No money is ever put on them.", "bool"),
    F("universe.min_price", "General", "Minimum stock price", "Stocks below this price are not scanned.", "float", 1, 1000, "$"),
    F("universe.min_dollar_volume", "General", "Minimum daily dollar volume", "Average 30-day volume × price.", "float", 1e6, 1e9, "$"),
    F("universe.crypto_top_n", "General", "Number of coins", "Top coins by market cap (stablecoins excluded).", "int", 10, 250),
    F("universe.symbol_limit", "General", "Symbol limit", "Scan only the first N symbols (0 = no limit). Useful for testing.", "int", 0, 5000),
    F("odds.shrink_k", "Signals: scoring & history", "Shrink symbol history", "0 = off. Otherwise a symbol's own history is blended with the setup's universe history: weight n / (n + k). Small samples count less.", "int", 0, 200),
    F("odds.require_positive_bucket", "Signals: scoring & history", "Only BUY where the setup works now", "No Confirmed when the setup's universe history in today's market state (benchmark vs SMA200) is negative.", "bool"),
    F("odds.max_bars", "Signals: scoring & history", "Maximum holding period", "Trades exit at the close after this many bars.", "int", 3, 120, "bars"),
    F("odds.target_r", "Signals: scoring & history", "Target", "Profit target as a multiple of risk.", "float", 1, 10, "R"),
    F("odds.min_cases", "Signals: scoring & history", "Min cases (symbol)", "History on one symbol counts only above this sample.", "int", 3, 100),
    F("odds.min_setup_cases", "Signals: scoring & history", "Min cases (universe)", "Universe history counts only above this sample.", "int", 10, 500),
    F("scoring.confirm_min_score", "Signals: scoring & history", "Confirmed threshold", "Minimum score for Confirmed.", "int", 0, 100),
    F("scoring.watch_min_score", "Signals: scoring & history", "Watch threshold", "Minimum score for Watch.", "int", 0, 100),
    F("scoring.weights.setup", "Signals: scoring & history", "Stock weight: setup quality", "Points for pattern quality (default 30).", "int", 0, 50, "pts"),
    F("scoring.weights.relative_strength", "Signals: scoring & history", "Stock weight: relative strength", "Points for strength vs SPY/BTC (default 20).", "int", 0, 50, "pts"),
    F("scoring.weights.history", "Signals: scoring & history", "Stock weight: history", "Points for historical expectancy (default 25).", "int", 0, 50, "pts"),
    F("scoring.weights.liquidity", "Signals: scoring & history", "Stock weight: liquidity", "Points for dollar volume (default 10).", "int", 0, 50, "pts"),
    F("scoring.weights.regime", "Signals: scoring & history", "Stock weight: market regime", "Points for the regime score (default 15).", "int", 0, 50, "pts"),
    F("crypto_overrides.scoring.weights.setup", "Signals: scoring & history", "Crypto weight: setup quality", "Points for setup quality on crypto signals (default same as stocks; kept separate so changing the stock weights does not change crypto).", "int", 0, 100, "pts"),
    F("crypto_overrides.scoring.weights.relative_strength", "Signals: scoring & history", "Crypto weight: relative strength", "Points for relative strength on crypto signals (default same as stocks; kept separate so changing the stock weights does not change crypto).", "int", 0, 100, "pts"),
    F("crypto_overrides.scoring.weights.history", "Signals: scoring & history", "Crypto weight: history", "Points for history on crypto signals (default same as stocks; kept separate so changing the stock weights does not change crypto).", "int", 0, 100, "pts"),
    F("crypto_overrides.scoring.weights.liquidity", "Signals: scoring & history", "Crypto weight: liquidity", "Points for liquidity on crypto signals (default same as stocks; kept separate so changing the stock weights does not change crypto).", "int", 0, 100, "pts"),
    F("crypto_overrides.scoring.weights.regime", "Signals: scoring & history", "Crypto weight: market regime", "Points for market regime on crypto signals (default same as stocks; kept separate so changing the stock weights does not change crypto).", "int", 0, 100, "pts"),
    F("account.funds", "Trade plan", "Funds you can buy", "Brokers in the EU and the UK don't sell US-listed ETFs (SPY, IEF, ...) to retail clients. Choose \"european\" to get the same portfolio in funds they do sell: US dollar lines in London, same markets, same decisions. Tested 2019-2026: about 0.5% a year less than with the US funds. A change takes effect at the next weekly check. Alpaca paper always trades the US funds.", "choice", choices=("us", "european")),
    F("account.currency", "Trade plan", "Your currency", "Shows the account in the money you live on too, and how much of its change came from the dollar. Rates of the European Central Bank. Prices, orders and sizes stay in dollars.", "choice", choices=CURRENCIES),
    F("account.whole_shares", "Trade plan", "Whole shares only", "Turn on if your broker doesn't sell parts of a share. The list then asks for the nearest whole number of each fund and puts what is left in T-bills. Replayed 2018–2026 it cost about 0.7% a year with $2,000 and next to nothing from $5,000 up.", "bool"),
    F("account.cash_check", "Trade plan", "Cash check", "A BUY is never worth more than your free cash: capital minus the portfolios' shares, open positions and today's higher-ranked BUYs. It is resized, or waits.", "bool"),
    F("account.crypto_cap", "Trade plan", "Crypto cap", "Coins move together with Bitcoin, so several crypto BUYs are close to one bet: crypto signal positions plus the crypto portfolios stay under the cap below; a crypto BUY above it is cut or waits.", "bool"),
    F("account.crypto_cap_pct", "Trade plan", "Crypto cap size", "All crypto together (signals + the crypto portfolios' shares) at most this % of capital.", "float", 5, 100, "%"),
    F("account.fractional_shares", "Trade plan", "Fractional shares", "Turn on if your broker sells parts of a share. With whole shares, a small account skips expensive stocks and buys less than planned: at $10,000 about 7% of the stock trades are lost and the rest average 81% of the planned size (tested: little effect on the whole account, since other signals use the cash). Alpaca paper still gets whole shares.", "bool"),
    F("account.rebalance_band_pct", "Trade plan", "No-trade band", "At a rebalance, a momentum or fast-trend holding within this % of its target size is left alone. Saves costs; 0 = always trade to the exact size.", "float", 0, 100, "%"),
    F("account.reserve_portfolios", "Trade plan", "Portfolios use their share", "Count the capital shares of the portfolios that are on as spent. Turn off if you only follow the daily signals.", "bool"),
    F("plan.reduced_risk_mult", "Trade plan", "Risk in a reduced regime", "Multiplier on your risk per trade when the regime allows only reduced (or no) entries.", "float", 0, 1, "×"),
    F("plan.min_atr_mult", "Trade plan", "Minimum stop distance", "Stop at least this many ATRs below entry.", "float", 0.5, 5, "ATR"),
    F("plan.max_atr_mult", "Trade plan", "Maximum stop distance", "Stop at most this many ATRs below entry.", "float", 1, 10, "ATR"),
    F("plan.wide_stop_pct", "Trade plan", "Wide-stop warning", "Warn when the stop is further than this below entry.", "float", 1, 50, "%"),
    F("plan.max_position_pct", "Trade plan", "Maximum position size", "Cap per position as % of capital.", "float", 1, 100, "%"),
    F("costs.stocks", "Costs", "Round-trip cost (stocks)", "Commissions + slippage, as a fraction (0.001 = 0.1%).", "float", 0, 0.02),
    F("costs.crypto", "Costs", "Round-trip cost (crypto)", "Commissions + slippage, as a fraction (0.002 = 0.2%).", "float", 0, 0.03),
    F("costs.fx_pct", "Costs", "Currency conversion (stocks)", "What your broker charges to convert your money to USD and back, per conversion. Paid twice per trade; added to every stock simulation and tracked trade.", "float", 0, 3, "%"),
    F("costs.per_order_usd", "Costs", "Fixed fee per order (stocks)", "Your broker's fixed or minimum fee per order. Today, under Trades to place, says what it costs you a year. Also shown on each BUY's plan in money and as a share of that position (it can't go into R-based history).", "float", 0, 100, "$"),
    F("account.tax_pct_stocks", "Costs", "Tax on stock profit", "Your tax rate on realised stock profit, for the after-tax estimate of the account value. It can depend on your broker (local or foreign) and how long you held; check it with your tax office or accountant — the app gives no tax advice.", "float", 0, 60, "%"),
    F("account.tax_pct_crypto", "Costs", "Tax on crypto profit", "Your tax rate on realised crypto profit (plus any health-insurance contribution you owe), for the after-tax estimate. Check it with your tax office or accountant.", "float", 0, 60, "%"),
    F("validation.recent_years", "Data quality", "Out-of-sample split", "Stats compares older years with the last N years of history.", "int", 1, 8, "years"),
    F("quality.max_move", "Data quality", "Suspicious daily move", "Warn when a close-to-close move is larger than this (0.6 = 60%; crypto 0.9).", "float", 0.2, 5),
    F("quality.stale_days", "Data quality", "Stale data", "Warn when the last bar is older than this many trading days.", "int", 1, 60, "days"),
    F("quality.error_window", "Data quality", "Blocking window", "Broken bars within the last N bars skip the symbol; older ones are warnings.", "int", 50, 2000, "bars"),
    F("news.lookback_days", "News & sentiment", "News lookback", "Headlines older than this are ignored.", "int", 1, 30, "days"),
    F("news.event_veto_days", "News & sentiment", "Catalyst event veto window", "Block signals with a blocking catalyst-calendar event within this many trading days, signal day included.", "int", 0, 20, "days"),
    F("news.veto_enabled.event", "News & sentiment", "Veto: catalyst calendar", "Block signals before events you marked as blocking (Settings → Catalyst calendar).", "bool"),
    F("news.filing_offering_days", "News & sentiment", "Share-offering filing window", "Block stocks with a 424B4/424B5 offering filing within this many days (SEC filings via Nasdaq).", "int", 1, 120, "days"),
    F("news.filing_shelf_days", "News & sentiment", "Shelf-registration warning window", "Warn about S-3/S-1/F-3/424B3 filings within this many days.", "int", 1, 365, "days"),
    F("news.veto_enabled.filing", "News & sentiment", "Veto: share-offering filing", "Block stocks that just filed a share-offering prospectus (424B4/424B5).", "bool"),
    F("news.veto_enabled.dilution", "News & sentiment", "Veto: dilution / offering", "Block stocks with recent share-offering news.", "bool"),
    F("news.veto_enabled.investigation", "News & sentiment", "Veto: investigation / fraud", "Block stocks with recent investigation, lawsuit or fraud news.", "bool"),
    F("news.veto_enabled.hack", "News & sentiment", "Veto: hack / exploit", "Block coins with recent hack or exploit news.", "bool"),
    F("news.veto_enabled.delisting", "News & sentiment", "Veto: delisting", "Block coins with recent delisting news.", "bool"),
    F("sentiment.crowded_bullish", "News & sentiment", "Crowded: bullish share", "StockTwits bullish share that counts as crowded.", "float", 0.5, 1),
    F("sentiment.crowded_rate_mult", "News & sentiment", "Crowded: message rate", "Message rate vs normal that counts as crowded.", "float", 1, 20, "×"),
    F("sentiment.bearish_below", "News & sentiment", "Bearish below", "Bullish share under this costs points.", "float", 0, 0.5),
    F("alpaca.enabled", "Integrations", "Alpaca paper trading", "Connect your free Alpaca paper account (alpaca.markets → Paper Trading). Switch on “Trade the portfolios too” as well: the portfolios are what the app puts money on. Signals with money on them go as bracket orders. Paper money only — this app can't reach a live account.", "bool", section="Alpaca: switch and keys"),
    F("alpaca.auto", "Integrations", "Send automatically after each stocks run", "Off: send from Admin → Connections with a button. On: today's BUYs are sent when the daily stocks run finishes.", "bool", section="Alpaca: switch and keys"),
    F("alpaca.portfolios", "Integrations", "Trade the portfolios too", "Send each portfolio's rebalance to your paper account after the run that makes it: ETFs as fractional orders, coins as Alpaca crypto orders. Each portfolio trades only what it bought itself.", "bool", section="Alpaca: switch and keys"),
    F("alpaca.trial", "Integrations", "Send the live trial's Nasdaq trades", "Buys and sells QQQ on your paper account whenever the trial does, up to $10,000 at a time, long or short, never overnight. The Trial page then compares the price Alpaca filled with the price decided on.", "bool", section="Alpaca: switch and keys"),
    F("alpaca.price_cap", "Integrations", "Price cap on BUY orders", "Send stock BUYs as limit / stop-limit orders that won't fill more than the cap above the planned entry. Tested 2026-12-23 and not adopted: in the backtest, trades that gapped past 0.25R did well before 2024 and lost slightly since.", "bool", section="Alpaca: switch and keys"),
    F("alpaca.price_cap_r", "Integrations", "Price cap, in R", "How far above the planned entry a BUY may still fill, as a share of the stop distance.", "float", section="Alpaca: switch and keys", min=0.05, max=1),
    F("alpaca.key_id", "Integrations", "Paper API key ID", "From your Alpaca paper account (Home → API Keys). Sent only to paper-api.alpaca.markets.", "text", section="Alpaca: switch and keys"),
    F("alpaca.secret", "Integrations", "Paper API secret key", "Stored in this app's database, never shown again here, used only for requests to Alpaca. Leave empty to keep the stored one.", "text", secret=True, section="Alpaca: switch and keys"),
    F("reddit.client_id", "Integrations", "Reddit app client ID (optional)", "Without it, Reddit is read through its public search, which Reddit may refuse. Create a free app at reddit.com/prefs/apps (type: script) and paste its ID here. Sent only to reddit.com.", "text", section="Reddit news (optional)"),
    F("reddit.client_secret", "Integrations", "Reddit app secret (optional)", "The secret of the same Reddit app. Stored in this app's database, never shown again here, used only for requests to reddit.com. Leave empty to keep the stored one.", "text", secret=True, section="Reddit news (optional)"),
    F("alerts.ntfy_topic", "Integrations", "Phone alerts: ntfy topic", "Install the free ntfy app, subscribe to a topic name only you know (long and random, like a password) and paste it here. After each run you get one push: portfolio trades to place, new BUYs, SELL alerts on your positions, a failed run or stale price data. Empty = off. Only symbols and actions are sent.", "text", section="Phone alerts"),
    F("alerts.ntfy_server", "Integrations", "ntfy server", "Leave as is, or use your own ntfy server.", "text", section="Phone alerts"),
    F("alerts.weekly", "Integrations", "Weekly summary", "On Saturday morning: how your account did next to SPY, and which checks come in the next days. In percent, never in dollars. Only once you have confirmed trades in the app.", "bool", section="Phone alerts"),
    F("alerts.quiet", "Integrations", "Hold alerts at night", "The crypto run ends after midnight in Europe. Alerts from the night are then sent together in the morning.", "bool", section="Phone alerts"),
    F("alerts.quiet_from", "Integrations", "Night starts", "In the time zone of the server (TZ in docker-compose.yml).", "time", section="Phone alerts"),
    F("alerts.quiet_until", "Integrations", "Night ends", "Waiting alerts go out within ten minutes after this.", "time", section="Phone alerts"),
    F("crypto_pro.enabled", "Integrations", "Crypto Pro enabled", "Off hides Crypto Pro from the menu and stops it trading everywhere: the always-on brain goes idle and open pages stop. Its database, trades and settings are kept; an open position stays as it is (its SL/TP are not watched while off), so close it first if needed. Switch back on to continue.", "bool", section="Crypto Pro"),
    *signal_strategy("pullback", "Trend pullback", [
        F("setups.pullback.min_pullback", "Setups", "Pullback minimum depth", "Distance from the prior 20-day high.", "float", 0.01, 0.3),
        F("setups.pullback.max_depth_pct", "Setups", "Pullback maximum depth", "Optional: skip pullbacks deeper than this below the prior 20-day high (0.20 = 20%; 0 = off).", "float", 0, 0.6),
        F("setups.pullback.max_depth_atr", "Setups", "Pullback maximum depth (ATR)", "Optional: skip pullbacks deeper than this many ATR(14) below the prior 20-day high (0 = off).", "float", 0, 10),
        F("setups.pullback.require_close_above_sma20", "Setups", "Pullback: close above SMA20", "Optional: require the signal-day close above its 20-day average.", "bool"),
    ]),
    *signal_strategy("high52", "52-week high breakout", [
        F("setups.high52.volume_mult", "Setups", "Breakout volume multiple", "Breakout-day volume vs 50-day average.", "float", 1, 5, "×"),
    ]),
    *signal_strategy("momentum_burst", "Momentum burst", [
        F("setups.momentum_burst.min_return", "Setups", "Momentum burst min move (stocks)", "Minimum one-day gain.", "float", 0.01, 0.2),
        F("crypto_overrides.setups.momentum_burst.min_return", "Setups", "Momentum burst min move (crypto)", "Minimum one-day gain (also scales with volatility).", "float", 0.01, 0.3),
    ]),
    *momentum_portfolio(),
    *core_book(),
    *crypto_trend(),
]
BY_KEY = {f.key: f for f in SCHEMA}
# Settings that change simulated trades or the validation records: changing one recomputes universe statistics.
STATS_PATHS = ("setups", "costs", "validation.recent_years", "plan.stop_buffer", "plan.min_atr_mult",
               "plan.max_atr_mult", "plan.trigger_buffer", "plan.exit_mode", "plan.trail_max_bars",
               "plan.chandelier_atr", "odds.shrink_k", "odds.max_bars", "odds.trigger_bars", "odds.target_r",
               "odds.max_years", "odds.min_cases", "odds.min_setup_cases")
STATS_PREFIXES = tuple(p + "." for p in STATS_PATHS) + STATS_PATHS + tuple(f"crypto_overrides.{p}" for p in STATS_PATHS)
STRATEGY_STATS_RE = re.compile(r"^strategies\.[^.]+\.(crypto\.|stocks\.)?plan\.")  # a strategy's own exit settings


def changes_stats(key: str) -> bool:
    return key.startswith(STATS_PREFIXES) or bool(STRATEGY_STATS_RE.match(key))


TIME_RE = re.compile(r"^(\d{1,2}):(\d{2})$")


def _read(d: dict, f: Field) -> Any:
    v = _lookup(d, f.key)
    if f.type == "time":
        return f"{int(v['hour']):02d}:{int(v['minute']):02d}"
    return v


def current(overrides: dict[str, Any]) -> list[dict]:
    base = load_defaults()
    eff = apply_overrides(base, overrides)
    out = []
    for f in SCHEMA:
        value, default = _read(eff, f), _read(base, f)
        row = {**asdict(f), "value": value, "default": default, "overridden": value != default}
        if f.secret:
            row["value"] = "" if not value else "•••• set"
            row["default"] = ""
        out.append(row)
    return out


def _coerce(f: Field, raw: Any) -> tuple[dict[str, Any], str | None]:
    if f.type == "time":
        m = TIME_RE.match(str(raw).strip())
        if not m or int(m[1]) > 23 or int(m[2]) > 59:
            return {}, "Use HH:MM (24h)"
        return {f"{f.key}.hour": int(m[1]), f"{f.key}.minute": int(m[2])}, None
    if f.type == "text":
        v = str(raw if raw is not None else "").strip()
        if len(v) > 200:
            return {}, "At most 200 characters"
        return {f.key: v}, None
    if f.type == "choice":
        if raw not in f.choices:
            return {}, f"Must be one of: {', '.join(f.choices)}"
        return {f.key: raw}, None
    if f.type == "bool":
        if not isinstance(raw, bool):
            return {}, "Must be true or false"
        return {f.key: raw}, None
    try:
        num = float(raw)
    except (TypeError, ValueError):
        return {}, "Must be a number"
    if f.type == "int":
        if num != int(num):
            return {}, "Must be a whole number"
        num = int(num)
    if (f.min is not None and num < f.min) or (f.max is not None and num > f.max):
        return {}, f"Must be between {f.min:g} and {f.max:g}"
    return {f.key: num}, None


def validate(patch: dict[str, Any], overrides: dict[str, Any]) -> tuple[dict[str, Any], dict[str, str]]:
    cleaned: dict[str, Any] = {}
    errors: dict[str, str] = {}
    for key, raw in patch.items():
        f = BY_KEY.get(key)
        if f is None:
            errors[key] = "Unknown setting"
            continue
        if f.secret and (raw in (None, "") or str(raw).startswith("••••")):
            continue  # unchanged
        vals, err = _coerce(f, raw)
        if err:
            errors[key] = err
        else:
            cleaned.update(vals)
    if not errors:
        eff = apply_overrides(load_defaults(), {**overrides, **cleaned})
        rules = (("scoring.watch_min_score", "scoring.confirm_min_score", "Watch threshold must be below the Confirmed threshold"),
                 ("plan.min_atr_mult", "plan.max_atr_mult", "Minimum stop distance must be below the maximum"))
        for low, high, msg in rules:
            if _lookup(eff, low) >= _lookup(eff, high):
                errors[low if low in patch or high not in patch else high] = msg
        confirm = _lookup(eff, "scoring.confirm_min_score")
        for prefix in ("scoring.weights.", "crypto_overrides.scoring.weights."):
            total = sum(_lookup(eff, prefix.rstrip(".")).values())
            touched = [k for k in patch if k.startswith(prefix)] or (["scoring.confirm_min_score"] if "scoring.confirm_min_score" in patch else [])
            if total < confirm and touched:
                errors[touched[0]] = (f"The weights add up to {total:g} — below the Confirmed threshold ({confirm:g}), "
                                      "so no signal could ever be Confirmed")
    return cleaned, errors
