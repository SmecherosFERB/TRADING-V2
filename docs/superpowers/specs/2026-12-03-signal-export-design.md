# Signal export for Claude — short design

Date: 2026-12-03 · Status: approved in conversation (user: only a "Download .md" button, with all the
information needed in the file)

## Why
The user wants a second opinion from Claude on a signal: one click downloads a self-contained Markdown
file they attach to a Claude chat.

## Goals
- A single **Download .md** button on the Signal detail page (no copy button).
- File name `TRADING-V2_<SYMBOL>_<setup>_<signal_date>.md`.
- Self-contained: Claude needs nothing else to judge the setup.

## Non-goals
- Export for symbols without a signal (needs a new page; separate request).
- Sending anything to an external service — the file goes only to the user's browser.

## Approach
One backend endpoint renders the Markdown from the stored signal, bars, regime and settings; the
frontend button is a plain download link. Rejected: building the text in the browser (duplicates
backend data/logic and could drift from what the app computed).

## File contents (in order)
1. **Request to Claude** — role (swing-trading analyst), what to assess (strengths, risks, take/skip with
   reasons, invalidation, stop/target adjustments, what to watch at the next open), reminder that the
   data is end-of-day and that it should say if anything is missing.
2. **Signal** — symbol, market, setup (name + one-line rule description), signal date, status, score with
   breakdown (points / max per component), reasons, rule checklist, vetoed flag.
3. **Trade plan** — entry type and price, stop, risk per unit and %, targets 2R/3R, quantity, risk amount,
   position value, holding rule (max bars), account capital and risk % used.
4. **Historical odds** — on the symbol and across the universe: cases, win rate, expectancy, average win,
   not triggered, low-sample flag, Monte Carlo target-before-stop; last historical cases table; survivorship
   caveat.
5. **Tracked outcome** so far (state, entry/exit, R, MFE/MAE, days held).
6. **Market regime** on the signal date — score, zone, exposure ceiling, entries, confidence, every component
   with score and detail.
7. **News & sentiment** — earnings date and trading days to it, headlines (date, source, tags, link),
   StockTwits sentiment (bullish share, tagged count, rate vs normal, label), unavailable sources.
8. **Price data** — key levels computed from the bars at the signal date: last close, SMA 20/50/150/200,
   EMA 20, ATR 14 (and % of price), 52-week high/low and distance, 20-day average volume and dollar volume,
   1/3/6/12-month returns; then the last 120 daily bars as a Markdown table (date, O, H, L, C, volume).
9. **How this app works** — data sources, end-of-day timing, setups' rules, score components and
   thresholds (current settings), R and expectancy definitions, simulation rules (costs, same-bar stop
   rule, max holding, untriggered buy-stop expiry), veto rules — values read from the current settings.
10. Disclaimer line (not financial advice; generated <timestamp UTC>; app version).

## Interface
- `GET /api/signals/{id}/export.md` → `text/markdown; charset=utf-8`, `Content-Disposition: attachment;
  filename="..."`; 404 when the signal does not exist. Bars missing → the price section says so.
- Frontend: "Download .md" link-button in the Signal detail header (`<a href=... download>`).

## Left to the builder
Exact wording, number formatting (prices 2–6 decimals by magnitude), table widths.
