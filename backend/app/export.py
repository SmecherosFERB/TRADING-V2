"""Self-contained Markdown export of one signal, meant to be attached to a Claude chat."""
from __future__ import annotations

import re
from datetime import datetime

import pandas as pd

from app.config import get_param
from app.engine.setups.base import clean
from app.indicators import atr, ema, sma

SETUP_NAMES = {"vcp": "VCP (volatility contraction pattern)", "momentum_burst": "Momentum burst",
               "pullback": "Trend pullback", "high52": "52-week high breakout", "gap_up": "News gap (long)",
               "breakdown": "Breakdown (short)", "failed_rally": "Failed rally (short)",
               "break_retest": "Break & retest", "break_retest_short": "Break & retest (short)"}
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
    "gap_up": "Open ≥ 8% above the prior close on volume ≥ 3× the 50-day average, closing in the upper half of the day's "
              "range (usually earnings or major news). Entry: buy stop just above the gap day's high; stop below its low.",
    "breakdown": "SHORT. Close below the prior 52-week low on volume > 1.5× the 50-day average, closing in the bottom 25% "
                 "of the range, with SMA50 below SMA200. Entry: sell short at the next open; stop above the last 10 bars' high.",
    "failed_rally": "SHORT. Downtrend (SMA50 < SMA200, SMA50 falling, close < SMA200); a rally ≥ 5% off the 20-day low "
                    "reaches EMA20/EMA50 and fails with a bearish candle. Entry: sell stop just below the day's low.",
    "break_retest": "Close ≥ 1% above the highest high of the prior 50 bars on volume ≥ 1.3× the 50-day average, "
                    "closing in the upper half, above SMA200; price then moves ≥ 3% higher and, 2–15 bars after the break, "
                    "comes back within 1% of the broken level for the first time, closes back above it (no deeper than "
                    "3% through it) in the upper half of the day's range. Entry: buy stop just above the retest day's "
                    "high; stop below the last 3 bars' low.",
    "break_retest_short": "SHORT. The mirror of Break & retest: close ≥ 1% below the lowest low of the prior 50 bars on "
                          "volume, below SMA200; price falls ≥ 3% further, then the first bounce back to the broken "
                          "level fails, closing back below it in the lower half of the range. Entry: sell stop just "
                          "below the retest day's low; stop above the last 3 bars' high.",
}


def setup_rule(name: str, market: str) -> str:
    """Rule text for a setup, including optional filters that are switched on."""
    txt = SETUP_RULES[name]
    if name == "pullback":
        p = get_param("setups.pullback", market)
        extra = []
        if p.get("max_depth_pct"):
            extra.append(f"pullback at most {p['max_depth_pct'] * 100:g}% below the 20-day high")
        if p.get("max_depth_atr"):
            extra.append(f"pullback at most {p['max_depth_atr']:g} ATR below the 20-day high")
        if p.get("require_close_above_sma20"):
            extra.append("close above SMA20")
        if extra:
            txt += " Optional filters on (current settings): " + "; ".join(extra) + "."
    return txt


CHECK_LABELS = {
    "new_high": "Close above the 52-week high", "volume_expansion": "Above-average volume",
    "strong_close": "Close near the high of the day", "uptrend": "50-day average above 200-day",
    "sma50_rising": "50-day average rising", "above_sma200": "Price above 200-day average",
    "ema_touch": "Touched EMA 20/50", "reversal_candle": "Reversal candle", "real_pullback": "Pullback of at least 5%",
    "trend_template": "Minervini trend template", "contractions": "Shrinking contractions",
    "tight_last": "Tight last contraction", "near_pivot": "Near the pivot", "volume_dry_up": "Volume drying up",
    "big_move": "Big one-day gain", "tight_base": "Tight base beforehand",
    "not_too_deep": "Pullback not too deep", "above_sma20": "Close above 20-day average",
    "big_gap": "Big gap up", "volume_surge": "Very high volume", "holds_gap": "Holds the gap into the close",
    "new_low": "Close below the 52-week low", "weak_close": "Close near the low of the day",
    "downtrend": "50-day average below 200-day", "sma50_falling": "50-day average falling",
    "below_sma200": "Price below 200-day average", "bearish_candle": "Bearish candle", "real_rally": "Rally of at least 5%",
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


def _spct(x: float | None) -> str:
    return "n/a" if x is None or pd.isna(x) else f"{x * 100:+.1f}%"


def _r(x: float | None) -> str:
    return "n/a" if x is None else f"{x:+.2f}R"


def export_filename(signal: dict) -> str:
    sym = re.sub(r"[^A-Za-z0-9._-]", "-", str(signal["symbol"]))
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
            "", "Setup data is end-of-day, as of the signal date. Lines marked \"as of export time\" (float, short "
                "interest, pre-market) are snapshots taken when this file was generated; outside pre-market hours "
                "the pre-market value is the previous session's. Say clearly if something important is missing.", ""]


def exit_rule_text(mode: str, direction: str = "long", market: str | None = None) -> str:
    side = "above" if direction == "short" else "below"
    n, trail = get_param("odds.max_bars", market), get_param("plan.trail_max_bars", market)
    return {
        "fixed": f"stop, 2R target, or close after {n} bars, whichever comes first",
        "partial_trail": f"stop; sell half at the 2R target and move the stop on the rest to the entry; sell the rest on "
                         f"a close {side} EMA20 or after {trail} bars",
        "trail_ema20": f"stop, or a close {side} EMA20 (no fixed target), at most {trail} bars",
        "chandelier": f"trailing stop {get_param('plan.chandelier_atr', market):g} ATR from the best price since entry "
                      f"(never looser than the initial stop), at most {trail} bars",
    }.get(mode, mode)


def _signal(s: dict) -> list[str]:
    out = ["## Signal", "",
           f"- **Symbol:** {s['symbol']} ({'US stock' if s['market'] == 'stocks' else 'crypto'})",
           f"- **Setup:** {SETUP_NAMES.get(s['setup'], s['setup'])}",
           f"- **Direction:** {'Short — start on paper (borrow costs, squeeze risk)' if s.get('direction') == 'short' else 'Long'}",
           f"- **Signal date:** {s['signal_date']}",
           f"- **Status:** {STATUS.get(s['status'], s['status'])}{' (vetoed by news/earnings)' if s.get('vetoed') else ''}",
           f"- **Score:** {s['score']:.1f}", "", "| Score component | Points | Max |", "|---|---:|---:|"]
    weights = {**((s.get("context") or {}).get("score_weights") or get_param("scoring.weights", s["market"])),
               "sentiment": 10}
    for k, v in (s.get("breakdown") or {}).items():
        mx = "−10…0" if k == "sentiment" else weights.get(k, "")
        out.append(f"| {BREAKDOWN.get(k, k)} | {v:.1f} | {mx} |")
    out += ["", "**Why the app produced this status:**"] + [f"- {r}" for r in s.get("reasons") or []]
    out += ["", "**Setup rule checklist:**"]
    out += [f"- [{'x' if ok else ' '}] {CHECK_LABELS.get(k, k)}" for k, ok in (s.get("checks") or {}).items()]
    return out + [""]


def _plan(s: dict, settings: dict | None) -> list[str]:
    short = s.get("direction") == "short"
    risk = abs(s["entry"] - s["stop"])
    stop_order = (f"sell stop: only if price trades down to this level within {get_param('odds.trigger_bars')} bars"
                  if short else
                  f"buy stop: only if price trades up to this level within {get_param('odds.trigger_bars')} bars")
    out = ["## Trade plan", "",
           f"- **Entry:** {fmt_px(s['entry'])} — "
           + (stop_order if s["entry_type"] == "buy_stop"
              else ("sell short " if short else "") + "at the next open (price shown is the signal-day close, an estimate)"),
           f"- **Stop:** {fmt_px(s['stop'])} (risk {fmt_px(risk)} per unit = {_pct(risk / s['entry'])} of entry)",
           f"- **Target 2R:** {fmt_px(s['target_2r'])} · **Target 3R:** {fmt_px(s['target_3r'])}",
           f"- **Quantity:** {s['qty']:g} · **Risk amount:** {s['risk_amount']:,.2f} · "
           f"**Position value:** {s['position_value']:,.2f}",
           f"- **Exit rule:** {exit_rule_text(s.get('exit_mode') or 'fixed', s.get('direction') or 'long', s['market'])}"]
    sz = s.get("sizing")
    if sz:
        regime_txt = {"yes": "entries allowed", "reduced": "reduced entries", "no": "no new entries"}.get(
            sz.get("entries"), sz.get("entries"))
        out.append(f"- **Sized on the signal date with capital {sz['capital']:,.0f}, risk {sz['risk_pct']:.1f}% "
                   f"(effective {sz['effective_risk_pct']:.1f}% — regime: {regime_txt})**; regime cap "
                   f"{sz['exposure_ceiling']:.0f}% of capital ({'binding' if _cap_binding(s, sz) else 'not binding'})")
    else:
        out.append("- **Sized on the signal date with:** unknown (signal predates sizing records)")
    if settings:
        from app.engine.plan import resize

        now = resize(s, settings)
        out.append(f"- **With your current settings (capital {float(settings['capital']):,.0f}, risk "
                   f"{float(now['risk_pct']):.1f}%, effective {now['effective_risk_pct']:.1f}%):** "
                   f"{now['qty']:g} units, risk {now['risk_amount']:,.2f}, position value {now['position_value']:,.2f}")
    return out + [""]


def _cap_binding(s: dict, sz: dict) -> bool:
    per_unit = abs(s["entry"] - s["stop"])
    if per_unit <= 0:
        return False
    risk_qty = sz["capital"] * sz["effective_risk_pct"] / 100 / per_unit
    risk_qty = int(risk_qty) if s["market"] == "stocks" else risk_qty * 0.999
    return s["qty"] < risk_qty


def _odds_block(title: str, o: dict | None, mc: bool) -> list[str]:
    if not o or not o.get("n"):
        return [f"**{title}:** no historical cases."]
    nt = f", buy stops not triggered {o.get('not_triggered', 0)}" if mc else ""
    lines = [f"**{title}:** {o['n']} cases{' (small sample)' if o.get('low_sample') else ''} — win rate "
             f"{_pct(o.get('win_rate'), 0)}, expectancy {_r(o.get('expectancy'))}, average win {_r(o.get('avg_r'))}{nt}"]
    if mc:
        mc_v = o.get("mc_target_first")
        lines.append("- Monte Carlo (10,000 paths from this symbol's own daily moves): target before stop "
                     + (_pct(mc_v, 0) if mc_v is not None else "not available (too little history)"))
    return lines


def _uncertainty(s: dict, bars) -> list[str]:
    from app.engine.insights import insights

    ins = insights(s, bars)
    out = ["**Uncertainty & warnings**"]

    def rng(ci):
        return f"{ci[0] * 100:.0f}–{ci[1] * 100:.0f}%" if ci else "n/a"

    out.append(f"- Win rate on this symbol: 95% range {rng(ins['winrate_ci_symbol'])}; across the universe: "
               f"95% range {rng(ins['winrate_ci_setup'])}")
    e = ins["expectancy_ci_symbol"]
    out.append(f"- Expectancy on this symbol: 95% range {e[0]:+.2f}R to {e[1]:+.2f}R" if e
               else "- Expectancy on this symbol: too few cases for a range")
    out += [f"- ⚠️ {w['text']}" for w in ins["warnings"]] or ["- No structure warnings."]
    return out + [""]


def _odds(s: dict, bars=None) -> list[str]:
    min_sym, min_uni = get_param("odds.min_cases"), get_param("odds.min_setup_cases")
    out = ["## Historical odds", "",
           f"Every past occurrence of the same setup in the last {get_param('odds.max_years')} years, simulated with "
           "the same entry/stop/target rules and costs.", ""]
    sym, uni = s.get("odds_symbol") or {}, s.get("odds_setup") or {}
    out += _odds_block("On this symbol", sym, True) + [""]
    out += _odds_block("Across the universe", uni, False)
    bucket_txt = {"bull": "the same market state as the signal day (benchmark SPY/BTC above its 200-day average)",
                  "bear": "the same market state as the signal day (benchmark SPY/BTC below its 200-day average)",
                  "all": "all market states (the same-state sample was too small or unavailable)"}
    out += [f"- Universe history covers {bucket_txt.get(uni.get('bucket'), 'a market state not recorded (statistics predate bucket labels)')}.",
            "- Caveat: universe history uses today's symbols (survivors); delisted names are missing, so it is "
            "slightly optimistic.", ""]
    ou = s.get("odds_used")
    if ou and get_param("odds.shrink_k", s["market"]) and ou.get("win_rate") is not None:
        used = (f"a blend of this symbol's history and the universe history (weight n / (n + "
                f"{get_param('odds.shrink_k', s['market'])}) on the symbol's {sym.get('n', 0)} cases) — win rate "
                f"{_pct(ou['win_rate'], 0)}, expectancy {_r(ou.get('expectancy'))}")
    elif sym.get("n", 0) >= min_sym:
        used = f"symbol history (≥ {min_sym} cases)"
    elif uni.get("n", 0) >= min_uni:
        used = f"universe history (the symbol has fewer than {min_sym} cases)"
    else:
        used = f"none — both samples are too small (symbol < {min_sym}, universe < {min_uni}), history adds 0 points"
    out += [f"**Used for the score: {used}.**", ""]
    out += _uncertainty(s, bars)
    cases = (s.get("odds_symbol") or {}).get("cases") or []
    if cases:
        out += ["| Past signal | Result | R |", "|---|---|---:|"]
        out += [f"| {c['signal_date']} | {c['state']} | {c['r']:+.2f} |" for c in cases[-20:]]
    return out + [""]


OUTCOME = {"pending": "Waiting for entry", "open": "In the trade", "target": "Target hit", "stop": "Stop hit",
           "expired": "Closed at max holding period", "not_triggered": "Not triggered", "trail": "Trailing exit"}


def _outcome(s: dict) -> list[str]:
    o = s.get("outcome")
    if not o:
        return ["## Tracked outcome", "", "Not tracked (only Confirmed, Watch and vetoed signals are tracked).", ""]
    if o["state"] == "pending":
        return ["## Tracked outcome", "", "Waiting for entry — nothing has happened after the signal yet.", ""]
    return ["## Tracked outcome", "",
            "What happened after the signal date is in the **Hindsight** appendix at the end, so it does not bias "
            "the assessment.", ""]


def _hindsight(s: dict) -> list[str]:
    o = s.get("outcome")
    if not o or o["state"] == "pending":
        return []
    return ["## Hindsight (after the signal date — do not use for the assessment)", "",
            f"- **State:** {OUTCOME.get(o['state'], o['state'])}",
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
        note = " (crowding not checked yet: no normal-rate history for this symbol)" if not sent.get("baseline") else ""
        out.append(f"- **StockTwits:** {_pct(sent.get('bullish_pct'), 0)} bullish of {sent.get('tagged')} tagged "
                   f"messages; rate {sent.get('msgs_per_hour')} msgs/h vs normal {sent.get('baseline') or 'n/a'}; "
                   f"label: {sent.get('label')}{note}")
    else:
        out.append("- **StockTwits:** unavailable")
    if c.get("unavailable"):
        out.append(f"- **Unavailable sources:** {', '.join(c['unavailable'])}")
    fl = c.get("filings")
    if fl:
        shelf = {(f["form"], f["filed"]) for f in c.get("shelf") or []}
        out += ["", "**SEC filings (last 90 days, via Nasdaq):**"]
        for f in fl:
            base = f["form"].removesuffix("/A")
            note = (" — share offering prospectus" if base in ("424B4", "424B5") else
                    " — shelf registration: the company can sell new shares" if (f["form"], f["filed"]) in shelf else "")
            out.append(f"- {f['filed']} · {f['form']}{note}")
    elif "filings" in (c.get("unavailable") or []):
        out += ["", "**SEC filings:** unavailable (source down); the headline dilution check was used instead."]
    news = c.get("news") or []
    out += ["", "**Recent headlines:**" if news else "No recent headlines."]
    for n in news:
        tags = f" [{', '.join(n['tags'])}]" if n.get("tags") else ""
        title = " ".join(str(n["title"]).split()).replace("[", "\\[").replace("]", "\\]")
        link = str(n["link"]).replace("(", "%28").replace(")", "%29").replace(" ", "%20")
        out.append(f"- {n['published'][:10]} · {n['source']} · [{title}]({link}){tags}")
    return out + [""]


def _position(p: dict | None) -> list[str]:
    if not p:
        return []
    out = ["## My position", "",
           f"- **Bought** {p['qty']:g} at {fmt_px(p['entry'])} on {p['opened_at']} · stop now {fmt_px(p['stop'])} "
           f"(initial {fmt_px(p['initial_stop'])}) · target {fmt_px(p['target']) if p.get('target') else 'n/a'}"]
    if p.get("status") == "closed":
        out.append(f"- **Closed** at {fmt_px(p['exit_price'])} on {p['closed_at']}")
    alerts = p.get("alerts") or []
    out += [f"- **Alert:** {a['text']}" for a in alerts] or ["- No open alerts."]
    return out + [""]


def _events(events: list[dict] | None) -> list[str]:
    out = ["### Catalyst calendar (entered by the user)", ""]
    if not events:
        return out + ["No events entered for this symbol from the signal date on.", ""]
    for e in events:
        rule = "blocks signals" if e.get("block") else "informational"
        out.append(f"- {e['day']} · {e['kind']} · {e['note']} ({rule})")
    return out + [""]


def _company(s: dict, enr: dict | None) -> list[str]:
    out = ["## Company & sector context", ""]
    if s["market"] != "stocks":
        return out + ["Not applicable for crypto.", ""]
    if enr is None:
        return out + ["Not loaded for this export.", ""]
    p, sh, etf = enr.get("profile"), enr.get("short"), enr.get("etf")
    if p:
        flt = f"{p['float_shares'] / 1e6:,.1f}M shares" if p.get("float_shares") else "n/a"
        out.append(f"- **Sector / industry:** {p.get('sector') or 'n/a'} / {p.get('industry') or 'n/a'} · "
                   f"**Float:** {flt} (as of export time)")
        if p.get("premarket_close") is not None:
            chg = p.get("premarket_change")
            out.append(f"- **Pre-market snapshot (as of export time):** {fmt_px(p['premarket_close'])}"
                       + (f" ({chg:+.1f}%)" if chg is not None else ""))
    else:
        out.append("- **Sector / industry / float:** unavailable")
    if sh:
        pct = f"{sh['pct_float'] * 100:.1f}% of float, " if sh.get("pct_float") is not None else ""
        out.append(f"- **Short interest:** {sh['shares'] / 1e6:,.2f}M shares ({pct}{sh['days_to_cover']:.1f} days to "
                   f"cover), settlement {sh['settlement_date']} (as of export time)")
    else:
        out.append("- **Short interest:** unavailable")
    if etf:
        trend = ", ".join(t for t, ok in (("above SMA50", etf.get("above_sma50")),
                                          ("above SMA200", etf.get("above_sma200"))) if ok) or "below SMA50/SMA200"
        rs = f"; the stock's 3-month return vs the ETF: {_pct(etf.get('rs_3m'))}" if etf.get("rs_3m") is not None else ""
        out.append(f"- **Sector ETF {etf['symbol']}** (as of {etf['as_of']}, the signal date): 1M {_pct(etf.get('ret_1m'))}, "
                   f"3M {_pct(etf.get('ret_3m'))}, {trend}{rs}")
    else:
        out.append("- **Sector ETF:** unavailable")
    out += _insider_lines(enr.get("insiders"))
    return out + [""]


def _insider_lines(ins: dict | None) -> list[str]:
    if not ins:
        return ["- **Insider transactions:** unavailable"]
    sm = ins["summary"]
    out = [f"- **Insiders (Nasdaq, as of export time):** last 3 months {sm['buys_3m']} open-market buys / "
           f"{sm['sells_3m']} sells, net {sm['net_shares_3m']:+,} shares; last 12 months {sm['buys_12m']} buys / "
           f"{sm['sells_12m']} sells, net {sm['net_shares_12m']:+,} shares"]
    if ins.get("trades"):
        out += ["", "  | Date | Insider | Relation | Type | Shares | Price |", "  |---|---|---|---|---|---|"]
        for t in ins["trades"]:
            px = fmt_px(t["price"]) if t.get("price") else "n/a"
            kind = t["type"] + (" — not an open-market trade" if t.get("open_market") is False else "") \
                + (" — planned (10b5-1)" if t.get("planned") else "")
            out.append(f"  | {t['date']} | {t['insider']} | {t['relation']} | {kind} | {t['shares']:,} | {px} |")
    return out


def _levels(s: dict, enr: dict | None) -> list[str]:
    out = ["## Market levels & last session", ""]
    if enr is None:
        return out + ["Not loaded for this export.", ""]
    lv = enr.get("market_levels") or {}
    for sym in ("SPY", "QQQ"):
        m = lv.get(sym)
        if not m:
            out.append(f"- {sym}: not in the local cache")
            continue
        parts = [f"close {fmt_px(m['close'])} (as of {m['as_of']})"]
        for k, name in (("sma50", "SMA50"), ("sma200", "SMA200")):
            if m.get(k) is not None:
                parts.append(f"{name} {fmt_px(m[k])} ({_spct(m.get('pct_vs_' + k))} vs it)")
        if m.get("pct_from_52w_high") is not None:
            parts.append(f"{_spct(m['pct_from_52w_high'])} from the 52-week high")
        out.append(f"- **{sym}:** " + ", ".join(parts))
    se = enr.get("session")
    day = "regular session" if s["market"] == "stocks" else "UTC day"
    if se:
        out.append(f"- **{s['symbol']} on the signal date ({day}, 5-minute bars):** VWAP {fmt_px(se['vwap'])}, "
                   f"high {fmt_px(se['high'])}, low {fmt_px(se['low'])}, close {fmt_px(se['close'])} "
                   f"({'above' if se['close'] >= se['vwap'] else 'below'} VWAP), volume {se['volume']:,.0f}")
    else:
        out.append(f"- **{s['symbol']} VWAP on the signal date:** unavailable (Yahoo keeps 5-minute bars ~60 days)")
    return out + [""]


def _big_moves_lines(moves: list[dict]) -> list[str]:
    if not moves:
        return ["", "Big moves in the last 60 bars: none."]
    out = ["", "Biggest moves in the last 60 bars (up to 5 days with |move| ≥ 5%):"]
    for m in moves:
        vr = f", volume {m['volume_ratio']:.1f}× its 20-day average" if m.get("volume_ratio") else ""
        if m.get("headlines"):
            why = "; ".join(m["headlines"])
        elif m.get("search_headlines"):
            why = "news search results (may be unrelated): " + "; ".join(m["search_headlines"])
        else:
            why = "cause not in the free news feed"
        out.append(f"- {m['date']}: {m['change'] * 100:+.1f}%{vr} — {why}")
    return out


def _prices(s: dict, bars: pd.DataFrame | None, enr: dict | None = None) -> list[str]:
    out = ["## Price data", ""]
    if bars is None or bars.empty:
        return out + ["Price history not available (cache empty for this symbol).", ""]
    b = clean(bars)
    b = b[b.index <= pd.Timestamp(s["signal_date"])]
    if b.empty:
        return out + ["Price history not available for the signal date.", ""]
    c = b["close"]
    lb = int(get_param("setups.lookback_52w", s["market"]))
    last = float(c.iloc[-1])

    def at(series):
        v = series.iloc[-1]
        return None if pd.isna(v) else float(v)

    def ret(months):
        past = c.asof(b.index[-1] - pd.DateOffset(months=months))
        if past is None or pd.isna(past) or past <= 0 or b.index[0] > b.index[-1] - pd.DateOffset(months=months):
            return None
        return last / float(past) - 1

    lows = b["low"].iloc[-lb:]
    hi, lo = float(b["high"].iloc[-lb:].max()), float(lows[lows > 0].min()) if (lows > 0).any() else None
    a14 = at(atr(b))
    out += [f"Key levels as of {b.index[-1].date()} (signal date):", "",
            f"- Close {fmt_px(last)} · SMA20 {fmt_px(at(sma(c, 20)))} · SMA50 {fmt_px(at(sma(c, 50)))} · "
            f"SMA150 {fmt_px(at(sma(c, 150)))} · SMA200 {fmt_px(at(sma(c, 200)))} · EMA20 {fmt_px(at(ema(c, 20)))}",
            f"- ATR14 {fmt_px(a14)} ({_pct(a14 / last if a14 else None)} of price)",
            f"- 52-week high {fmt_px(hi)} ({_pct(last / hi - 1)} from it) · low {fmt_px(lo)} "
            f"({_pct(last / lo - 1) if lo else 'n/a'} above)",
            f"- 20-day avg volume {float(b['volume'].iloc[-20:].mean()):,.0f} · avg dollar volume "
            f"{float((b['close'] * b['volume']).iloc[-20:].mean()):,.0f}",
            f"- Returns: 1M {_pct(ret(1))} · 3M {_pct(ret(3))} · 6M {_pct(ret(6))} · 12M {_pct(ret(12))}",
            *_big_moves_lines(enr["big_moves"] if enr else _bm(s, bars)),
            "", f"Last {min(TABLE_BARS, len(b))} daily bars (oldest first):", "",
            "| Date | Open | High | Low | Close | Volume |", "|---|---:|---:|---:|---:|---:|"]
    for ts, r in b.iloc[-TABLE_BARS:].iterrows():
        out.append(f"| {ts.date()} | {fmt_px(r.open)} | {fmt_px(r.high)} | {fmt_px(r.low)} | {fmt_px(r.close)} | "
                   f"{r.volume:,.0f} |")
    return out + [""]


def _how(market: str) -> list[str]:
    w = get_param("scoring.weights", market)
    news, sent = get_param("news"), get_param("sentiment")
    out = ["## How this app works", "",
           "- **Data:** free end-of-day data — Yahoo Finance/Stooq (stocks), Binance/Yahoo (crypto), TradingView "
           "scanner (universe, earnings dates), FRED/Yahoo (VIX), public breadth CSVs, CoinGecko, Binance/OKX "
           "funding, Yahoo/Google News RSS, StockTwits, Nasdaq (insider trades, short interest), Yahoo 5-minute bars "
           "(VWAP). Signals are computed after the daily close.",
           "- **Setups:**"] + [f"  - *{SETUP_NAMES[k]}*: {setup_rule(k, market)}" for k in SETUP_RULES]
    out += [f"- **Score (0–100):** setup quality {w['setup']}, relative strength vs SPY/BTC (63-day) "
            f"{w['relative_strength']}, historical expectancy {w['history']}, liquidity {w['liquidity']}, market "
            f"regime {w['regime']}; sentiment adds −10…0. Confirmed ≥ {get_param('scoring.confirm_min_score')} with "
            f"entries allowed and positive history; Watch ≥ {get_param('scoring.watch_min_score')}.",
            "- **R** = (exit − entry) / (entry − stop); **expectancy** = average R per trade, after costs. "
            "Win rate counts trades with R > 0 (including positive exits at the max holding period); buy stops "
            f"that never triggered are excluded from win rate and expectancy. Symbol history counts from "
            f"{get_param('odds.min_cases')} cases, universe history from {get_param('odds.min_setup_cases')}.",
            f"- **Simulation:** costs {get_param('costs.stocks') * 100:.1f}% (stocks) / "
            f"{get_param('costs.crypto') * 100:.1f}% (crypto) round trip; if stop and target are hit on the same bar it "
            f"counts as a stop; max holding {get_param('odds.max_bars')} bars; a buy stop not triggered within "
            f"{get_param('odds.trigger_bars')} bars expires; target {get_param('odds.target_r')}R; gaps exit at the open.",
            f"- **Vetoes:** stock earnings within {get_param('earnings.skip_days')} trading days (including the signal day; each strategy can set its own, and a report within {get_param('earnings.half_days')} trading days halves the size); "
            f"catalyst-calendar events marked as blocking within {news['event_veto_days']} trading days (entered by "
            f"the user); headline tags {', '.join(news['veto']['stocks'])} (stocks) and "
            f"{', '.join(news['veto']['crypto'])} (crypto, ticker must appear) — dilution looks back "
            f"{news['dilution_lookback_days']} days, other tags {news['lookback_days']} days; keyword-based, not AI. StockTwits crowded (≥ "
            f"{sent['crowded_bullish'] * 100:.0f}% bullish and ≥ {sent['crowded_rate_mult']}× normal rate) costs "
            f"{abs(sent['crowded_points'])} points; bearish (< {sent['bearish_below'] * 100:.0f}% bullish) costs "
            f"{abs(sent['bearish_points'])}.",
            "- **Market regime:** stocks combine breadth, uptrend ratio, SPY/QQQ trend, distribution days, VIX and "
            "Follow-Through Day; crypto combines BTC trend, altcoin breadth, BTC dominance, funding, drawdown/volatility "
            "and momentum. Low confidence caps entries at 'reduced'.", ""]
    return out


def _bm(s: dict, bars) -> list[dict]:
    from app.providers.enrich import big_moves

    return big_moves(bars, s["signal_date"], (s.get("context") or {}).get("news"))


def render_signal_markdown(signal: dict, bars: pd.DataFrame | None, regime: dict | None, now: datetime,
                           version: str, settings: dict | None = None, enrichment: dict | None = None,
                           events: list[dict] | None = None, position: dict | None = None) -> str:
    """The signal as a Markdown report, with its own strategy's settings (exit rule, risk) where they apply."""
    from app.config import strategy_scope
    from app.engine.actions import strategy_of

    with strategy_scope(strategy_of(signal.get("setup"))):
        return _render(signal, bars, regime, now, version, settings, enrichment, events, position)


def _render(signal, bars, regime, now, version, settings, enrichment, events, position) -> str:
    s = signal
    lines = [f"# {s['symbol']} — {SETUP_NAMES.get(s['setup'], s['setup'])} signal ({s['signal_date']})", ""]
    lines += _request(s) + _signal(s) + _plan(s, settings) + _odds(s, bars) + _outcome(s) + _position(position)
    lines += _regime(regime)
    lines += _news(s) + _events(events) + _company(s, enrichment) + _levels(s, enrichment) + _prices(s, bars, enrichment) + _how(s["market"]) + _hindsight(s)
    lines += ["---", f"*Generated by TRADING-V2 ({version}) on {now.strftime('%Y-%m-%d %H:%M UTC')}. "
                     "Not financial advice.*", ""]
    return "\n".join(lines)
