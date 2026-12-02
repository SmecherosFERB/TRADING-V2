"""Self-contained Markdown export of one signal, meant to be attached to a Claude chat."""
from __future__ import annotations

from datetime import datetime

import pandas as pd

from app.config import get_param
from app.indicators import atr, ema, sma

SETUP_NAMES = {"vcp": "VCP (volatility contraction pattern)", "momentum_burst": "Momentum burst",
               "pullback": "Trend pullback", "high52": "52-week high breakout"}
SETUP_RULES = {
    "vcp": "Minervini trend template (close > SMA50 > SMA150 > SMA200, SMA200 rising, ≥25% above the 52w low, "
           "within 25% of the 52w high) + three shrinking contractions over a 40-bar base (15/15/10 bars), the last "
           "one tight, close within 5% below the pivot (40-bar high), 10-day volume below the 50-day average. "
           "Entry: buy stop just above the pivot.",
    "momentum_burst": "One-day gain ≥ threshold (stocks 4%; crypto max(6%, 2× median daily move)) on volume above "
                      "the prior day and the 20-day average, after a tight 10-day base, closing in the top 30% of the "
                      "day's range. Entry: next open.",
    "pullback": "Uptrend (SMA50 > SMA200, SMA50 rising, close > SMA200), price pulls back ≥5% from the 20-day high and "
                "touches EMA20/EMA50, then a bullish reversal candle closing in the upper half. Entry: buy stop just "
                "above the signal day's high.",
    "high52": "Close above the prior 52-week high on volume > 1.5× the 50-day average, closing in the top 25% of the "
              "day's range. Entry: next open.",
}
CHECK_LABELS = {
    "new_high": "Close above the 52-week high", "volume_expansion": "Above-average volume",
    "strong_close": "Close near the high of the day", "uptrend": "50-day average above 200-day",
    "sma50_rising": "50-day average rising", "above_sma200": "Price above 200-day average",
    "ema_touch": "Touched EMA 20/50", "reversal_candle": "Reversal candle", "real_pullback": "Pullback of at least 5%",
    "trend_template": "Minervini trend template", "contractions": "Shrinking contractions",
    "tight_last": "Tight last contraction", "near_pivot": "Near the pivot", "volume_dry_up": "Volume drying up",
    "big_move": "Big one-day gain", "tight_base": "Tight base beforehand",
}
STATUS = {"confirmed": "Confirmed", "watch": "Watch", "no_buy": "No buy"}
BREAKDOWN = {"setup": "Setup quality", "relative_strength": "Relative strength", "history": "History",
             "liquidity": "Liquidity", "regime": "Market regime", "sentiment": "Sentiment"}
TABLE_BARS = 120


def fmt_px(x: float | None) -> str:
    if x is None or pd.isna(x):
        return "n/a"
    a = abs(x)
    if a >= 1000:
        return f"{x:,.2f}"
    if a >= 1:
        return f"{x:.2f}"
    return f"{x:.6g}" if a >= 1e-4 else f"{x:.10f}".rstrip("0")


def _pct(x: float | None, digits: int = 1) -> str:
    return "n/a" if x is None or pd.isna(x) else f"{x * 100:.{digits}f}%"


def _r(x: float | None) -> str:
    return "n/a" if x is None else f"{x:+.2f}R"


def export_filename(signal: dict) -> str:
    sym = str(signal["symbol"]).replace("/", "-")
    return f"TRADING-V2_{sym}_{signal['setup']}_{signal['signal_date']}.md"


def _request(s: dict) -> list[str]:
    return ["## Request", "",
            f"You are an experienced swing-trading analyst. Below is everything my signal app knows about a "
            f"**{SETUP_NAMES.get(s['setup'], s['setup'])}** signal on **{s['symbol']}** ({s['market']}) dated "
            f"{s['signal_date']}. Please assess it:",
            "1. Strengths of the setup and of the context.",
            "2. Main risks (technical, news/earnings, market regime, liquidity).",
            "3. Would you take this trade? Answer take / wait / skip, with your reasons.",
            "4. What would invalidate the setup?",
            "5. Would you adjust the entry, stop or target? Why?",
            "6. What should I watch at the next open?",
            "", "The data is end-of-day (as of the signal date). Say clearly if something important is missing.", ""]


def _signal(s: dict) -> list[str]:
    out = ["## Signal", "",
           f"- **Symbol:** {s['symbol']} ({'US stock' if s['market'] == 'stocks' else 'crypto'})",
           f"- **Setup:** {SETUP_NAMES.get(s['setup'], s['setup'])}",
           f"- **Signal date:** {s['signal_date']}",
           f"- **Status:** {STATUS.get(s['status'], s['status'])}{' (vetoed by news/earnings)' if s.get('vetoed') else ''}",
           f"- **Score:** {s['score']:.1f}", "", "| Score component | Points | Max |", "|---|---:|---:|"]
    weights = {**get_param("scoring.weights"), "sentiment": 10}
    for k, v in (s.get("breakdown") or {}).items():
        out.append(f"| {BREAKDOWN.get(k, k)} | {v:.1f} | {'±' if k == 'sentiment' else ''}{weights.get(k, '')} |")
    out += ["", "**Why the app produced this status:**"] + [f"- {r}" for r in s.get("reasons") or []]
    out += ["", "**Setup rule checklist:**"]
    out += [f"- [{'x' if ok else ' '}] {CHECK_LABELS.get(k, k)}" for k, ok in (s.get("checks") or {}).items()]
    return out + [""]


def _plan(s: dict, settings: dict | None) -> list[str]:
    risk = s["entry"] - s["stop"]
    out = ["## Trade plan", "",
           f"- **Entry:** {fmt_px(s['entry'])} — "
           + ("buy stop: only if price trades up to this level within 3 bars" if s["entry_type"] == "buy_stop"
              else "at the next open (price shown is the signal-day close, an estimate)"),
           f"- **Stop:** {fmt_px(s['stop'])} (risk {fmt_px(risk)} per unit = {_pct(risk / s['entry'])} of entry)",
           f"- **Target 2R:** {fmt_px(s['target_2r'])} · **Target 3R:** {fmt_px(s['target_3r'])}",
           f"- **Quantity:** {s['qty']:g} · **Risk amount:** {s['risk_amount']:,.2f} · "
           f"**Position value:** {s['position_value']:,.2f}",
           f"- **Exit rule:** stop, 2R target, or close after {get_param('odds.max_bars')} bars, whichever comes first"]
    if settings:
        out.append(f"- **Account settings used for sizing:** capital {settings['capital']:,.0f}, "
                   f"risk {settings['risk_pct']}% per trade (current settings)")
    return out + [""]


def _odds_block(title: str, o: dict | None, mc: bool) -> list[str]:
    if not o or not o.get("n"):
        return [f"**{title}:** no historical cases."]
    lines = [f"**{title}:** {o['n']} cases{' (small sample)' if o.get('low_sample') else ''} — win rate "
             f"{_pct(o.get('win_rate'), 0)}, expectancy {_r(o.get('expectancy'))}, average win {_r(o.get('avg_r'))}, "
             f"not triggered {o.get('not_triggered', 0)}"]
    if mc:
        mc_v = o.get("mc_target_first")
        lines.append("- Monte Carlo (10,000 paths from this symbol's own daily moves): target before stop "
                     + (_pct(mc_v, 0) if mc_v is not None else "not available (too little history)"))
    return lines


def _odds(s: dict) -> list[str]:
    out = ["## Historical odds", "",
           "Every past occurrence of the same setup in the last 10 years, simulated with the same entry/stop/target "
           "rules and costs.", ""]
    out += _odds_block("On this symbol", s.get("odds_symbol"), True) + [""]
    out += _odds_block("Across the universe", s.get("odds_setup"), False)
    out += ["- Caveat: universe history uses today's symbols (survivors); delisted names are missing, so it is "
            "slightly optimistic.", ""]
    cases = (s.get("odds_symbol") or {}).get("cases") or []
    if cases:
        out += ["| Past signal | Result | R |", "|---|---|---:|"]
        out += [f"| {c['signal_date']} | {c['state']} | {c['r']:+.2f} |" for c in cases[-20:]]
    return out + [""]


def _outcome(s: dict) -> list[str]:
    o = s.get("outcome")
    if not o:
        return ["## Tracked outcome", "", "Not tracked (only Confirmed, Watch and vetoed signals are tracked).", ""]
    return ["## Tracked outcome", "",
            f"- **State:** {o['state']} · **Entry:** {fmt_px(o['entry_price'])} ({o['entry_date'] or 'n/a'}) · "
            f"**Exit:** {fmt_px(o['exit_price'])} ({o['exit_date'] or 'n/a'})",
            f"- **R:** {_r(o['r'])} · **MFE:** {_r(o['mfe_r'])} · **MAE:** {_r(o['mae_r'])} · "
            f"**Bars held:** {o['bars_held'] or 0}", ""]


def _regime(r: dict | None) -> list[str]:
    if not r:
        return ["## Market regime", "", "Regime not available for this date.", ""]
    out = ["## Market regime", "",
           f"- **As of:** {r['as_of']} · **Score:** {r['score']:.1f}/100 · **Zone:** {r['zone']} · "
           f"**Max exposure:** {r['exposure_ceiling']:.0f}% · **New entries:** {r['entries']} · "
           f"**Confidence:** {r['confidence']}", "", "| Component | Score | Weight | Detail |", "|---|---:|---:|---|"]
    for k, c in (r.get("components") or {}).items():
        sc = "n/a" if c.get("score") is None else f"{c['score']:.0f}"
        out.append(f"| {k} | {sc} | {c.get('weight', '')} | {c.get('detail', '')} |")
    return out + [""]


def _news(s: dict) -> list[str]:
    c = s.get("context")
    if not c:
        return ["## News & sentiment", "", "No news/sentiment recorded for this signal.", ""]
    out = ["## News & sentiment", ""]
    if s["market"] == "stocks":
        if c.get("earnings_date"):
            days = c.get("earnings_in_days")
            out.append(f"- **Earnings:** next report {c['earnings_date']}"
                       + (f" ({days} trading days after the signal)" if days is not None else ""))
        elif "earnings" in (c.get("unavailable") or []):
            out.append("- **Earnings:** next report date unknown (source unavailable)")
        else:
            out.append("- **Earnings:** no upcoming report found")
    sent = c.get("sentiment")
    if sent:
        out.append(f"- **StockTwits:** {_pct(sent.get('bullish_pct'), 0)} bullish of {sent.get('tagged')} tagged "
                   f"messages; rate {sent.get('msgs_per_hour')} msgs/h vs normal {sent.get('baseline') or 'n/a'}; "
                   f"label: {sent.get('label')}")
    else:
        out.append("- **StockTwits:** unavailable")
    if c.get("unavailable"):
        out.append(f"- **Unavailable sources:** {', '.join(c['unavailable'])}")
    news = c.get("news") or []
    out += ["", "**Recent headlines:**" if news else "No recent headlines."]
    for n in news:
        tags = f" [{', '.join(n['tags'])}]" if n.get("tags") else ""
        out.append(f"- {n['published'][:10]} · {n['source']} · [{n['title']}]({n['link']}){tags}")
    return out + [""]


def _prices(s: dict, bars: pd.DataFrame | None) -> list[str]:
    out = ["## Price data", ""]
    if bars is None or bars.empty:
        return out + ["Price history not available (cache empty for this symbol).", ""]
    b = bars[bars.index <= pd.Timestamp(s["signal_date"])]
    if b.empty:
        return out + ["Price history not available for the signal date.", ""]
    c = b["close"]
    lb = int(get_param("setups.lookback_52w", s["market"]))
    last = float(c.iloc[-1])

    def at(series):
        v = series.iloc[-1]
        return None if pd.isna(v) else float(v)

    def ret(n):
        return (last / float(c.iloc[-n - 1]) - 1) if len(c) > n else None

    hi, lo = float(b["high"].iloc[-lb:].max()), float(b["low"].iloc[-lb:].min())
    a14 = at(atr(b))
    out += [f"Key levels as of {b.index[-1].date()} (signal date):", "",
            f"- Close {fmt_px(last)} · SMA20 {fmt_px(at(sma(c, 20)))} · SMA50 {fmt_px(at(sma(c, 50)))} · "
            f"SMA150 {fmt_px(at(sma(c, 150)))} · SMA200 {fmt_px(at(sma(c, 200)))} · EMA20 {fmt_px(at(ema(c, 20)))}",
            f"- ATR14 {fmt_px(a14)} ({_pct(a14 / last if a14 else None)} of price)",
            f"- 52-week high {fmt_px(hi)} ({_pct(last / hi - 1)} from it) · low {fmt_px(lo)} ({_pct(last / lo - 1)} above)",
            f"- 20-day avg volume {float(b['volume'].iloc[-20:].mean()):,.0f} · avg dollar volume "
            f"{float((b['close'] * b['volume']).iloc[-20:].mean()):,.0f}",
            f"- Returns: 1M {_pct(ret(21))} · 3M {_pct(ret(63))} · 6M {_pct(ret(126))} · 12M {_pct(ret(252))}",
            "", f"Last {min(TABLE_BARS, len(b))} daily bars (oldest first):", "",
            "| Date | Open | High | Low | Close | Volume |", "|---|---:|---:|---:|---:|---:|"]
    for ts, r in b.iloc[-TABLE_BARS:].iterrows():
        out.append(f"| {ts.date()} | {fmt_px(r.open)} | {fmt_px(r.high)} | {fmt_px(r.low)} | {fmt_px(r.close)} | "
                   f"{r.volume:,.0f} |")
    return out + [""]


def _how(market: str) -> list[str]:
    w = get_param("scoring.weights")
    news, sent = get_param("news"), get_param("sentiment")
    out = ["## How this app works", "",
           "- **Data:** free end-of-day data — Yahoo Finance/Stooq (stocks), Binance/Yahoo (crypto), TradingView "
           "scanner (universe, earnings dates), FRED/Yahoo (VIX), public breadth CSVs, CoinGecko, Binance/OKX "
           "funding, Yahoo/Google News RSS, StockTwits. Signals are computed after the daily close.",
           "- **Setups:**"] + [f"  - *{SETUP_NAMES[k]}*: {v}" for k, v in SETUP_RULES.items()]
    out += [f"- **Score (0–100):** setup quality {w['setup']}, relative strength vs SPY/BTC (63-day) "
            f"{w['relative_strength']}, historical expectancy {w['history']}, liquidity {w['liquidity']}, market "
            f"regime {w['regime']}; sentiment adds −10…0. Confirmed ≥ {get_param('scoring.confirm_min_score')} with "
            f"entries allowed and positive history; Watch ≥ {get_param('scoring.watch_min_score')}.",
            "- **R** = (exit − entry) / (entry − stop); **expectancy** = average R per trade, after costs.",
            f"- **Simulation:** costs {get_param('costs.stocks') * 100:.1f}% (stocks) / "
            f"{get_param('costs.crypto') * 100:.1f}% (crypto) round trip; if stop and target are hit on the same bar it "
            f"counts as a stop; max holding {get_param('odds.max_bars')} bars; a buy stop not triggered within "
            f"{get_param('odds.trigger_bars')} bars expires; target {get_param('odds.target_r')}R; gaps exit at the open.",
            f"- **Vetoes:** stock earnings within {news['earnings_veto_days']} trading days (including the signal day); "
            f"headline tags {', '.join(news['veto']['stocks'])} (stocks) and {', '.join(news['veto']['crypto'])} "
            f"(crypto, ticker must appear); keyword-based, not AI. StockTwits crowded (≥ "
            f"{sent['crowded_bullish'] * 100:.0f}% bullish and ≥ {sent['crowded_rate_mult']}× normal rate) costs "
            f"{abs(sent['crowded_points'])} points; bearish (< {sent['bearish_below'] * 100:.0f}% bullish) costs "
            f"{abs(sent['bearish_points'])}.",
            "- **Market regime:** stocks combine breadth, uptrend ratio, SPY/QQQ trend, distribution days, VIX and "
            "Follow-Through Day; crypto combines BTC trend, altcoin breadth, BTC dominance, funding, drawdown/volatility "
            "and momentum. Low confidence caps entries at 'reduced'.", ""]
    return out


def render_signal_markdown(signal: dict, bars: pd.DataFrame | None, regime: dict | None, now: datetime,
                           version: str, settings: dict | None = None) -> str:
    s = signal
    lines = [f"# {s['symbol']} — {SETUP_NAMES.get(s['setup'], s['setup'])} signal ({s['signal_date']})", ""]
    lines += _request(s) + _signal(s) + _plan(s, settings) + _odds(s) + _outcome(s) + _regime(regime)
    lines += _news(s) + _prices(s, bars) + _how(s["market"])
    lines += ["---", f"*Generated by TRADING-V2 ({version}) on {now.strftime('%Y-%m-%d %H:%M UTC')}. "
                     "Not financial advice.*", ""]
    return "\n".join(lines)
