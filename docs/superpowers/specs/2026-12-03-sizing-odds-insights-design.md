# Sizing fix, universe-odds fix, uncertainty & structure insights, richer export — design

Date: 2026-12-03 · Status: approved in conversation ("DA TOT")

## Why
External reviews (Claude, DeepSeek) of an exported signal found: (1) the plan size looked wrong — it was computed
with the settings of the signal day (10,000 / 1%) while the export claimed the current settings (1,000 / 2%);
"reduced entries" does not reduce risk; (2) "Across the universe: no historical cases" on the user's server —
universe stats computed during a run without the SPY benchmark leave the market-state buckets empty for 7 days;
(3) the app hides uncertainty (9-case win rates, history vs Monte Carlo disagreement) and structure risks
(target above the 52-week high, very wide stop); (4) the export lacks sector context, float/short interest,
the big recent moves and a pre-market snapshot.

## Goals
1. **Sizing.** Store the sizing inputs with each signal (`capital`, `risk_pct`, `effective_risk_pct`,
   `exposure_ceiling`, `entries`). In a regime with reduced (or no) entries, risk is multiplied by
   `plan.reduced_risk_mult` (default 0.5, Admin setting). The API and export show the plan as sized on the
   signal date **and** recomputed with the current settings ("With your current settings: N shares, risk X").
2. **Universe odds.** If the market-state bucket has fewer than `odds.min_setup_cases`, use the "all states"
   bucket and say so. A run without the benchmark only updates the "all" bucket (keeps previous bull/bear).
   Admin → System lists case counts per market/setup/bucket.
3. **Uncertainty & structure.** Wilson 95% interval for every win rate; 95% interval for symbol expectancy
   (from its cases); a warning when history and Monte Carlo differ by ≥ 25 points; warnings when the 2R target
   is above the 52-week high (as of the signal date) and when the stop is wider than `plan.wide_stop_pct`
   (default 10% of entry, Admin setting). Shown on the Signal page and in the export.
4. **Export enrichment (stocks).** New section "## Company & sector context": sector/industry, float, short
   interest (shares, % of float, days to cover, settlement date), pre-market snapshot — all labelled "as of export
   time"; sector ETF (mapped from sector/industry) 1M/3M return, vs SMA50/200 and the stock's relative strength vs
   it, computed **as of the signal date**. Price data gains "Big moves in the last 60 bars" (|move| ≥ max(5%,
   2.5× median absolute daily move)) with any recorded headline within ±1 day, else "cause not in the free news".

## Non-goals
Intraday data, acquisition terms, conference/catalyst calendars (no free source). Crypto gets no company context.

## Approach
Extend existing modules; new `app/engine/insights.py` (pure) and `app/providers/enrich.py` (export-time,
best-effort). Rejected: recomputing stored plans in place (would rewrite history and break tracking).

## Sources
TradingView scanner columns `sector, industry, float_shares_outstanding, premarket_close, premarket_change`;
Nasdaq `api.nasdaq.com/api/quote/{SYM}/short-interest?assetClass=stocks`; sector ETF bars through the existing
bar store (Yahoo → Stooq). Failures → "unavailable", never an error.

## Left to the builder
Exact sector→ETF map (SPDR sector ETFs, with industry overrides such as Biotechnology→XBI, Semiconductors→SMH,
Packaged Software→IGV, Regional Banks→KRE), wording, layout of the warnings card.
