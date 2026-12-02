# Pullback rules: do the suggested filters help?

Date: 2026-12-03 · Tool: `backend/scripts/compare_rules.py` · Decision: **defaults unchanged** (pending your approval)

## Question
An external review of an ABSI export suggested stricter pullback rules: maximum depth (≤ 20% or ≤ 2.5 ATR
below the prior 20-day high) and close above SMA20. They are now optional settings
(`setups.pullback.max_depth_pct`, `max_depth_atr`, `require_close_above_sma20`, all off by default).
This note measures them before anything changes.

## Method
- **Sample:** the first 320 symbols of the app's saved US universe (`us_static_universe.csv`, large and mid caps
  such as AAPL and NVDA) plus SPY/QQQ, daily bars from Yahoo/Stooq. 317 had enough history (≥ 220 bars).
- **Simulation:** the same as the app's universe odds. Signals are the pullback setup. Buy stop above the signal
  day's high, valid for the trigger window. Stop and 2R target as in the plan. Exit at the stop, the target or
  the time stop. Costs 0.1%. A stop and target on the same day count as a stop. Trades on one symbol do not overlap.
- **Ranges:** 95% Wilson range for the win rate; mean ± 1.96·sd/√n for expectancy.
- **Variants:** baseline, depth ≤ 20%, depth ≤ 2.5 ATR, close > SMA20, depth ≤ 20% + close > SMA20.

## Results — last 10 years

| Variant | Cases | Win rate (95% range) | Expectancy (95% range) | Not triggered |
|---|---:|---|---|---:|
| baseline | 10468 | 44.0% (43–45%) | +0.088R (+0.062…+0.113) | 2232 |
| depth20 | 10401 | 44.1% (43–45%) | +0.089R (+0.064…+0.115) | 2215 |
| depth2.5atr | 3957 | 45.1% (44–47%) | +0.111R (+0.070…+0.152) | 817 |
| sma20 | 6977 | 44.4% (43–46%) | +0.080R (+0.049…+0.110) | 1437 |
| depth20+sma20 | 6944 | 44.5% (43–46%) | +0.082R (+0.051…+0.113) | 1432 |

## Results — last 4 years (robustness)

| Variant | Cases | Win rate (95% range) | Expectancy (95% range) | Not triggered |
|---|---:|---|---|---:|
| baseline | 5107 | 43.4% (42–45%) | +0.087R (+0.049…+0.124) | 1059 |
| depth20 | 5062 | 43.4% (42–45%) | +0.088R (+0.050…+0.125) | 1053 |
| depth2.5atr | 1868 | 44.1% (42–46%) | +0.103R (+0.042…+0.164) | 413 |
| sma20 | 3408 | 43.8% (42–46%) | +0.076R (+0.031…+0.120) | 680 |
| depth20+sma20 | 3384 | 43.9% (42–46%) | +0.079R (+0.034…+0.123) | 677 |

## Reading
- **Depth ≤ 20%** changes almost nothing. Fewer than 1% of the setup's signals are deeper than 20%, because the
  setup already requires price above SMA200 and touching EMA20/50. On a volatile small cap like ABSI it would bite
  more often than on this large-cap sample.
- **Close > SMA20** removes a third of the trades and makes expectancy slightly *worse* in both windows (+0.080R vs
  +0.088R; +0.076R vs +0.087R). It does not help.
- **Depth ≤ 2.5 ATR** is the only one with a higher point estimate (+0.111R vs +0.088R; +0.103R vs +0.087R) and
  +1 point of win rate. But its range overlaps the baseline's almost completely. It also keeps only 38% of the trades,
  so total R over the period halves: about 440R vs 920R in 10 years. On this evidence the edge is not distinguishable
  from noise, and it costs most of the opportunities.

## Recommendation
Keep the defaults (all three filters off). If you want fewer, cleaner pullbacks and accept fewer signals,
`max_depth_atr: 2.5` is the only filter worth trying, in **Admin → Settings → Setups**. Then watch **Stats**: real
tracked outcomes are the arbiter.

## Caveats
Today's universe has no delisted names, so absolute numbers are optimistic (survivorship). The comparison
*between* variants is less affected than the absolute numbers. The sample is large and mid caps; small caps were
not tested. Reproduce with:

```bash
cd backend && uv run python scripts/compare_rules.py --bars ../data/bars --market stocks [--years 4]
```
