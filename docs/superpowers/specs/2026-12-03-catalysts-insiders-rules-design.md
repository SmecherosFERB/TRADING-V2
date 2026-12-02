# Catalysts, insiders, market levels and rule experiments — design

Date: 2026-12-03 · Status: approved in conversation ("OK FĂ-LE PE TOATE")

## Why
A Claude review of an ABSI export asked for the cause of big moves, a catalyst calendar (clinical readouts,
conferences), insider transactions, SPY/QQQ levels and intraday context, and suggested stricter pullback rules.
Probes showed Google News RSS supports date-window search (it surfaced the Nov 16 Guggenheim downgrade, a
December clinical readout and a shelf filing the 7-day news window missed) and Nasdaq serves insider trades.

## Goals
1. **News by date for big moves**: for each of the export's biggest moves, Google News RSS search
   `"<SYM>" after:<D-1> before:<D+2>` (≤ 5 headlines per move), in parallel within the export time budget.
   **Dilution look-back 30 days** (stocks): the pipeline also runs one Google News query per shortlisted stock
   for `<SYM> (offering OR "shelf registration" OR dilution) when:30d`; those headlines join the context and the
   dilution veto uses a 30-day window (`news.dilution_lookback_days`), other tags keep 7 days.
2. **Insider transactions** (stocks): Nasdaq `api/company/<SYM>/insider-trades` → 3-month and 12-month buys/sells
   counts, net shares, and the latest 10 transactions (insider, relation, date, type, shares, price). In the export
   and in a Signal-page card (fetched on demand).
3. **Catalyst calendar**: user-entered events per symbol (date, kind: clinical / conference / regulatory / other,
   note, block yes/no). Stored in SQLite; managed on the Settings page and from the Signal page. An event with
   block = yes within `news.event_veto_days` (default 5) trading days after the signal date (including that day)
   vetoes stock and crypto signals ("Event: <kind> — <note> on <date> (in N trading days)"); all upcoming events
   (next 60 days) are shown on the Signal page and in the export.
4. **Market levels & last session**: export section with SPY and QQQ close, SMA50/200, distance to them and to
   the 52-week high, as of the signal date (cached bars). For the signal date itself: VWAP, session high/low from
   Yahoo 5-minute bars (available only for the last ~60 days; otherwise "unavailable").
5. **Optional pullback rules + measured comparison**: settings `setups.pullback.max_depth_pct` (0 = off),
   `setups.pullback.max_depth_atr` (0 = off), `setups.pullback.require_close_above_sma20` (false). Defaults keep
   today's behaviour. A comparison script (`scripts/compare_rules.py`) replays the pullback setup over the cached
   universe for: baseline, depth ≤ 20%, depth ≤ 2.5 ATR, close > SMA20, and combinations; prints cases, win rate
   (Wilson range), expectancy per variant. Defaults change only if the user approves after seeing the numbers.

## Non-goals
Implied volatility, full intraday charts, acquisition terms, automatic conference calendars.

## Constraints
Free sources, best-effort, never blocking a signal or the export (export budget stays ~10 s); tests offline.

## Left to the builder
Event UI layout, exact Google query strings, number formatting.
