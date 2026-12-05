# Item 2: portfolio-level risk rules, plus easier use — design

Date: 2026-12-05 · Status: "start item 2, optimize the program, make it easier to use, keep advanced options in
Admin". The how was handed to Claude.

## Part A — portfolio risk rules (tested before anything changes)
Each trade's size is already volatility-aware: the stop is 1.5–3 ATR away, and risk per trade is a fixed % of
capital. What is missing are **portfolio** rules, which professional managers use. Two candidates:
1. **Correlation filter:** skip a new BUY when its 126-day daily-return correlation with any open position is
   ≥ 0.8. The idea is that a second copy of the same bet adds risk without adding a new edge.
2. **Drawdown brake:** risk half the normal amount while the account is 10R or more below its peak.

**Test:** `backend/scripts/portfolio_lab.py` replays the stock lab's trades (enabled long setups, live exit rule) as a
portfolio:
- trades are taken in signal order, with at most 8 open, one per symbol;
- every trade risks 1R, or ½R under the brake;
- equity counts closed trades at their exit date.
Metrics per period (older years vs last 3): total R, maximum drawdown (R), and MAR = total R ÷ |max drawdown|.

**Rule (fixed before the run):** a variant is adopted only if, in **both** periods, its MAR is higher than the
baseline's **and** its total R is at least 90% of the baseline's. Each variant is judged alone against the baseline;
if both pass, the pair is then tested together under the same rule.

If adopted:
- the correlation filter goes into the live portfolio limits (WAIT, "moves with X, correlation 0.86");
- the brake goes into sizing, measured on your recorded positions' R since their peak.
- Both get Admin switches, and the defaults follow the result.

## Part B — easier to use (no money logic changes)
- **Settings → Risk profile:** Careful / Normal / Bold set risk per trade, the open-risk limit and the maximum
  number of positions in one click. They map to existing values: Careful 0.5% / 4% / 6, Normal 1% / 6% / 8,
  Bold 1.5% / 9% / 10. The individual numbers stay in Admin. The profile shown is the one the current values
  match, or "Custom".
- **Today → "Your plan for today":** one short block at the top saying what to do — sells first, then buys,
  what is paused, and what the core trend says — with links to the details. Nothing new is computed.
- **Admin → Settings:** a search box and a "Changed only" filter, because there are now over 80 settings.

## Non-goals
New strategies, changes to setups or scoring.
