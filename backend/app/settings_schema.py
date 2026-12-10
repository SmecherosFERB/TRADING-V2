"""Editable advanced settings: schema, current values and validation of overrides."""
from __future__ import annotations

import re
from dataclasses import asdict, dataclass
from typing import Any, Literal

from app.config import _lookup, apply_overrides, load_defaults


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


F = Field
SCHEMA: list[Field] = [
    F("alpaca.enabled", "Alpaca paper trading", "Alpaca paper trading", "Send the stock BUYs to your free Alpaca paper account (alpaca.markets → Paper Trading) as bracket orders: entry, the plan's stop and 2R target. Paper money only — this app can't reach a live account.", "bool"),
    F("alpaca.auto", "Alpaca paper trading", "Send automatically after each stocks run", "Off: send from Admin → Alpaca with a button. On: today's BUYs are sent when the daily stocks run finishes.", "bool"),
    F("alpaca.key_id", "Alpaca paper trading", "Paper API key ID", "From your Alpaca paper account (Home → API Keys). Sent only to paper-api.alpaca.markets.", "text"),
    F("alpaca.secret", "Alpaca paper trading", "Paper API secret key", "Stored in this app's database, never shown again here, used only for requests to Alpaca. Leave empty to keep the stored one.", "text", secret=True),
    F("crypto_pro.enabled", "Crypto Pro", "Crypto Pro enabled", "Off hides Crypto Pro from the menu and stops it trading everywhere: the always-on brain goes idle and open pages stop. Its database, trades and settings are kept; an open position stays as it is (its SL/TP are not watched while off), so close it first if needed. Switch back on to continue.", "bool"),
    F("core_trend.budget_pct", "Core trend", "Core trend budget", "Share of capital held in BTC/ETH by the core trend (in its trend, cash otherwise). Separate from the setups' risk budget. 0 hides the card.", "int", 0, 100, "%"),
    F("schedule.stocks", "Schedule", "Stocks run time", "Daily run after the US close (New York time, Mon–Fri trading days).", "time", unit="New York"),
    F("schedule.crypto", "Schedule", "Crypto run time", "Daily run after the daily candle closes.", "time", unit="UTC"),
    F("odds.shrink_k", "History", "Shrink symbol history", "0 = off. Otherwise a symbol's own history is blended with the setup's universe history: weight n / (n + k). Small samples count less.", "int", 0, 200),
    F("odds.require_positive_bucket", "History", "Only BUY where the setup works now", "No Confirmed when the setup's universe history in today's market state (benchmark vs SMA200) is negative.", "bool"),
    F("plan.exit_mode", "Plan", "Exit rule (stocks)", "fixed = stop / 2R target / 20 days; partial_trail = sell half at 2R, stop to entry, rest on a close below EMA20; trail_ema20 = exit on a close below EMA20; chandelier = trailing stop 3 ATR below the highest high. Applies to new signals, history and alerts.", "choice", choices=("fixed", "partial_trail", "trail_ema20", "chandelier")),
    F("crypto_overrides.plan.exit_mode", "Plan", "Exit rule (crypto)", "Same choices, for crypto only. Default trail_ema20 — it beat the other exit rules on crypto in both the older and the recent years (strategy lab, 2026-12-04).", "choice", choices=("fixed", "partial_trail", "trail_ema20", "chandelier")),
    F("plan.trail_max_bars", "Plan", "Maximum holding (trailing exits)", "Trailing exit modes close the trade after this many bars.", "int", 5, 120, "bars"),
    F("plan.chandelier_atr", "Plan", "Chandelier distance", "Trailing stop distance below the highest high, in ATR(14).", "float", 1, 6, "ATR"),
    F("plan.short_risk_mult", "Plan", "Risk on shorts", "Shorts risk this fraction of the normal risk per trade (squeeze and gap risk).", "float", 0.1, 1),
    F("costs.short_daily", "Costs", "Short borrow / funding per day", "Daily cost of holding a short (stock borrow, crypto funding), as a fraction of the price.", "float", 0, 0.01),
    F("reddit.client_id", "News", "Reddit app client ID (optional)", "Without it, Reddit is read through its public search, which Reddit may refuse. Create a free app at reddit.com/prefs/apps (type: script) and paste its ID here. Sent only to reddit.com.", "text"),
    F("reddit.client_secret", "News", "Reddit app secret (optional)", "The secret of the same Reddit app. Stored in this app's database, never shown again here, used only for requests to reddit.com. Leave empty to keep the stored one.", "text", secret=True),
    F("risk.max_open_risk_pct", "Portfolio risk", "Maximum open risk", "Total risk of all open positions (entry − stop) × quantity, as % of capital. New BUYs are resized or wait.", "float", 1, 30, "%"),
    F("risk.max_positions", "Portfolio risk", "Maximum open positions", "New BUYs wait when this many positions are open.", "int", 1, 50),
    F("risk.max_per_sector", "Portfolio risk", "Maximum positions per sector", "Crypto counts as one sector; stocks with an unknown sector are not limited.", "int", 1, 20),
    F("validation.recent_years", "Data quality", "Out-of-sample split", "Stats compares older years with the last N years of history.", "int", 1, 8, "years"),
    F("quality.max_move", "Data quality", "Suspicious daily move", "Warn when a close-to-close move is larger than this (0.6 = 60%; crypto 0.9).", "float", 0.2, 5),
    F("quality.stale_days", "Data quality", "Stale data", "Warn when the last bar is older than this many trading days.", "int", 1, 60, "days"),
    F("quality.error_window", "Data quality", "Blocking window", "Broken bars within the last N bars skip the symbol; older ones are warnings.", "int", 50, 2000, "bars"),
    F("universe.min_price", "Universe", "Minimum stock price", "Stocks below this price are not scanned.", "float", 1, 1000, "$"),
    F("universe.min_dollar_volume", "Universe", "Minimum daily dollar volume", "Average 30-day volume × price.", "float", 1e6, 1e9, "$"),
    F("universe.crypto_top_n", "Universe", "Number of coins", "Top coins by market cap (stablecoins excluded).", "int", 10, 250),
    F("universe.symbol_limit", "Universe", "Symbol limit", "Scan only the first N symbols (0 = no limit). Useful for testing.", "int", 0, 5000),
    F("setups.enabled.vcp", "Setups", "VCP enabled", "Volatility contraction pattern.", "bool"),
    F("setups.enabled.momentum_burst", "Setups", "Momentum burst enabled", "Big up day on volume out of a tight base.", "bool"),
    F("setups.enabled.pullback", "Setups", "Pullback enabled", "Pullback to a rising EMA in an uptrend.", "bool"),
    F("setups.enabled.high52", "Setups", "52-week high breakout enabled", "Close above the 52-week high on volume.", "bool"),
    F("setups.enabled.gap_up", "Setups", "News gap enabled", "Gap up ≥ 8% on ≥ 3× volume that holds (earnings / major news). Long.", "bool"),
    F("setups.enabled.breakdown", "Setups", "Breakdown (short) enabled", "Close below the 52-week low on volume in a downtrend. SHORT — start on paper.", "bool"),
    F("setups.enabled.break_retest", "Setups", "Break & retest enabled", "Close above the 50-day high on volume, then the first pullback to that level holds; buy stop above the retest day. Long.", "bool"),
    F("setups.enabled.break_retest_short", "Setups", "Break & retest (short) enabled", "Mirror: close below the 50-day low on volume, then the first bounce back to that level fails. SHORT — start on paper.", "bool"),
    F("setups.enabled.failed_rally", "Setups", "Failed rally (short) enabled", "Rally into EMA20/50 fails in a downtrend. SHORT — start on paper.", "bool"),
    F("setups.gap_up.min_gap", "Setups", "News gap minimum", "Open vs prior close.", "float", 0.03, 0.5),
    F("setups.high52.volume_mult", "Setups", "Breakout volume multiple", "Breakout-day volume vs 50-day average.", "float", 1, 5, "×"),
    F("setups.momentum_burst.min_return", "Setups", "Momentum burst min move (stocks)", "Minimum one-day gain.", "float", 0.01, 0.2),
    F("crypto_overrides.setups.momentum_burst.min_return", "Setups", "Momentum burst min move (crypto)", "Minimum one-day gain (also scales with volatility).", "float", 0.01, 0.3),
    F("setups.vcp.max_last_contraction", "Setups", "VCP last contraction (stocks)", "Maximum depth of the last contraction.", "float", 0.02, 0.3),
    F("crypto_overrides.setups.vcp.max_last_contraction", "Setups", "VCP last contraction (crypto)", "Maximum depth of the last contraction.", "float", 0.02, 0.4),
    F("setups.pullback.min_pullback", "Setups", "Pullback minimum depth", "Distance from the prior 20-day high.", "float", 0.01, 0.3),
    F("setups.pullback.max_depth_pct", "Setups", "Pullback maximum depth", "Optional: skip pullbacks deeper than this below the prior 20-day high (0.20 = 20%; 0 = off).", "float", 0, 0.6),
    F("setups.pullback.max_depth_atr", "Setups", "Pullback maximum depth (ATR)", "Optional: skip pullbacks deeper than this many ATR(14) below the prior 20-day high (0 = off).", "float", 0, 10),
    F("setups.pullback.require_close_above_sma20", "Setups", "Pullback: close above SMA20", "Optional: require the signal-day close above its 20-day average.", "bool"),
    F("plan.reduced_risk_mult", "Plan", "Risk in a reduced regime", "Multiplier on your risk per trade when the regime allows only reduced (or no) entries.", "float", 0, 1, "×"),
    F("plan.min_atr_mult", "Plan", "Minimum stop distance", "Stop at least this many ATRs below entry.", "float", 0.5, 5, "ATR"),
    F("plan.max_atr_mult", "Plan", "Maximum stop distance", "Stop at most this many ATRs below entry.", "float", 1, 10, "ATR"),
    F("plan.wide_stop_pct", "Plan", "Wide-stop warning", "Warn when the stop is further than this below entry.", "float", 1, 50, "%"),
    F("plan.max_position_pct", "Plan", "Maximum position size", "Cap per position as % of capital.", "float", 1, 100, "%"),
    F("odds.max_bars", "Tracking", "Maximum holding period", "Trades exit at the close after this many bars.", "int", 3, 120, "bars"),
    F("odds.target_r", "Tracking", "Target", "Profit target as a multiple of risk.", "float", 1, 10, "R"),
    F("odds.min_cases", "Tracking", "Min cases (symbol)", "History on one symbol counts only above this sample.", "int", 3, 100),
    F("odds.min_setup_cases", "Tracking", "Min cases (universe)", "Universe history counts only above this sample.", "int", 10, 500),
    F("scoring.confirm_min_score", "Scoring", "Confirmed threshold", "Minimum score for Confirmed.", "int", 0, 100),
    F("scoring.watch_min_score", "Scoring", "Watch threshold", "Minimum score for Watch.", "int", 0, 100),
    F("scoring.weights.setup", "Scoring", "Stock weight: setup quality", "Points for pattern quality (default 30).", "int", 0, 50, "pts"),
    F("scoring.weights.relative_strength", "Scoring", "Stock weight: relative strength", "Points for strength vs SPY/BTC (default 20).", "int", 0, 50, "pts"),
    F("scoring.weights.history", "Scoring", "Stock weight: history", "Points for historical expectancy (default 25).", "int", 0, 50, "pts"),
    F("scoring.weights.liquidity", "Scoring", "Stock weight: liquidity", "Points for dollar volume (default 10).", "int", 0, 50, "pts"),
    F("scoring.weights.regime", "Scoring", "Stock weight: market regime", "Points for the regime score (default 15).", "int", 0, 50, "pts"),
    F("crypto_overrides.scoring.weights.setup", "Scoring", "Crypto weight: setup quality", "Points for setup quality on crypto signals (default same as stocks; kept separate so changing the stock weights does not change crypto).", "int", 0, 100, "pts"),
    F("crypto_overrides.scoring.weights.relative_strength", "Scoring", "Crypto weight: relative strength", "Points for relative strength on crypto signals (default same as stocks; kept separate so changing the stock weights does not change crypto).", "int", 0, 100, "pts"),
    F("crypto_overrides.scoring.weights.history", "Scoring", "Crypto weight: history", "Points for history on crypto signals (default same as stocks; kept separate so changing the stock weights does not change crypto).", "int", 0, 100, "pts"),
    F("crypto_overrides.scoring.weights.liquidity", "Scoring", "Crypto weight: liquidity", "Points for liquidity on crypto signals (default same as stocks; kept separate so changing the stock weights does not change crypto).", "int", 0, 100, "pts"),
    F("crypto_overrides.scoring.weights.regime", "Scoring", "Crypto weight: market regime", "Points for market regime on crypto signals (default same as stocks; kept separate so changing the stock weights does not change crypto).", "int", 0, 100, "pts"),
    F("news.lookback_days", "News & sentiment", "News lookback", "Headlines older than this are ignored.", "int", 1, 30, "days"),
    F("news.earnings_veto_days", "News & sentiment", "Earnings veto window", "Block stock signals with earnings within this many trading days (0 = off).", "int", 0, 20, "days"),
    F("news.veto_enabled.earnings", "News & sentiment", "Veto: upcoming earnings", "Block stock signals before earnings.", "bool"),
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
    F("costs.stocks", "Costs", "Round-trip cost (stocks)", "Commissions + slippage, as a fraction (0.001 = 0.1%).", "float", 0, 0.02),
    F("costs.crypto", "Costs", "Round-trip cost (crypto)", "Commissions + slippage, as a fraction (0.002 = 0.2%).", "float", 0, 0.03),
]
BY_KEY = {f.key: f for f in SCHEMA}
# Settings that change simulated trades or the validation records: changing one recomputes universe statistics.
STATS_PATHS = ("setups", "costs", "validation.recent_years", "plan.stop_buffer", "plan.min_atr_mult",
               "plan.max_atr_mult", "plan.trigger_buffer", "plan.exit_mode", "plan.trail_max_bars",
               "plan.chandelier_atr", "odds.shrink_k", "odds.max_bars", "odds.trigger_bars", "odds.target_r",
               "odds.max_years", "odds.min_cases", "odds.min_setup_cases")
STATS_PREFIXES = tuple(p + "." for p in STATS_PATHS) + STATS_PATHS + tuple(f"crypto_overrides.{p}" for p in STATS_PATHS)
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
