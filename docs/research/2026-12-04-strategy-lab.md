# Strategy lab — exits, odds shrinkage, market-state gate

Date: 2026-12-04 · Tool: `backend/scripts/strategy_lab.py` · Data: 317 US large/mid caps, 10 years of daily bars,
benchmark SPY · Split: older years vs the last 3 years (from 2023-12-04).

## Rule fixed before the run
A variant replaces the baseline only if its expectancy is higher in **both** periods **and** its total R in the
recent period is not lower (all long setups pooled; one factor at a time: exit mode first, then gate and shrinkage under
the adopted exit). Shrinkage: the k ∈ {0, 10, 20, 40} with the lowest recent Brier score, if it beats k = 0.

## Decisions
- **Exit rule → `partial_trail`** (sell half at 2R, move the stop to entry, sell the rest on a close below EMA20, at most
  40 bars). Expectancy +0.085R → +0.128R (older) and +0.128R → +0.175R (recent); total R +1,124 → +1,522 and
  +1,015 → +1,223. It improves every setup's expectancy in both periods. Win rate drops (45% → 42%) because the
  breakeven half sometimes stops at 0 — the money comes from letting a few winners run.
- **Market-state gate → not adopted.** Under the new exit it lowered older-period expectancy (+0.128R → +0.107R) and
  left the recent period unchanged; skipping a market state also skipped good trades. Available as an opt-in setting.
- **Odds shrinkage → k = 40.** Calibration error (Brier) falls steadily: 0.2551 (k = 0) → 0.2508 → 0.2480 → 0.2462
  (k = 40, recent period). A stock's own short history now counts with weight n / (n + 40): 9 cases ≈ 18%.
- Chandelier (3 ATR trailing stop) was a close second (+0.117R / +0.150R) but lower than partial_trail in both periods.
- The trailing-only exit (`trail_ema20`) was worse than the fixed target.

## Caveats
Today's universe has no delisted names (survivorship), so absolute numbers are optimistic; comparisons between
variants are less affected. Live tracked signals remain the real test (Stats → Can I trust the numbers?).

## Phase 3 — new setups (measured with the adopted exit rule)

Pre-registered: the news gap is enabled only if expectancy is positive in both periods with ≥ 100 recent cases; shorts
only if positive in both periods of the bear sample (SPY below SMA200) with ≥ 100 cases overall and ≥ 30 recent.

- **News gap (long) → stays disabled.** Positive in both periods (+0.17R on 139 older cases, +0.36R on 78 recent) but
  below the 100-recent-case bar, and both ranges include zero. Promising; switch it on in Admin → Settings → Setups if
  you want to follow it, ideally on paper first.
- **Breakdown and failed rally (short) → stay disabled.** They lose in every sample: −0.50R (older) / −0.71R (recent)
  on bear days, −0.37R / −0.51R on all days. With the fixed exit they are about −0.26R / −0.38R — no better than
  shorting random days (−0.29R on the same data, while random longs make +0.13R). On a universe of today's surviving
  stocks over a mostly rising decade, simple short setups have no edge; the survivorship bias also works against shorts.
  The short machinery (plan, odds, tracking, positions, alerts, UI) is in place for better short ideas.

### New setups — raw output
### gap_up — all days
| Variant | Setup | Period | Cases | Win rate (95%) | Expectancy (95%) | Total R | Max DD (R) | Profit factor |
|---|---|---|---:|---|---|---:|---:|---:|
| current | gap_up | older | 139 | 46.8% (39–55%) | +0.167R (-0.07…+0.40) | +23.2 | -16.5 | 1.31 |
| current | gap_up | recent | 78 | 39.7% (30–51%) | +0.362R (-0.13…+0.85) | +28.2 | -7.2 | 1.62 |
| current | ALL | older | 139 | 46.8% (39–55%) | +0.167R (-0.07…+0.40) | +23.2 | -16.5 | 1.31 |
| current | ALL | recent | 78 | 39.7% (30–51%) | +0.362R (-0.13…+0.85) | +28.2 | -7.2 | 1.62 |

### shorts — bear days (SPY below SMA200)
| Variant | Setup | Period | Cases | Win rate (95%) | Expectancy (95%) | Total R | Max DD (R) | Profit factor |
|---|---|---|---:|---|---|---:|---:|---:|
| current | breakdown | older | 331 | 25.7% (21–31%) | -0.472R (-0.59…-0.36) | -156.2 | -161.0 | 0.36 |
| current | breakdown | recent | 49 | 16.3% (9–29%) | -0.655R (-0.86…-0.45) | -32.1 | -32.1 | 0.17 |
| current | failed_rally | older | 1489 | 23.8% (22–26%) | -0.504R (-0.56…-0.45) | -750.1 | -750.1 | 0.39 |
| current | failed_rally | recent | 184 | 16.8% (12–23%) | -0.723R (-0.86…-0.59) | -133.1 | -133.1 | 0.23 |
| current | ALL | older | 1820 | 24.2% (22–26%) | -0.498R (-0.55…-0.45) | -906.3 | -906.8 | 0.38 |
| current | ALL | recent | 233 | 16.7% (12–22%) | -0.709R (-0.82…-0.59) | -165.2 | -165.2 | 0.21 |

### shorts — all days
| Variant | Setup | Period | Cases | Win rate (95%) | Expectancy (95%) | Total R | Max DD (R) | Profit factor |
|---|---|---|---:|---|---|---:|---:|---:|
| current | breakdown | older | 506 | 29.2% (25–33%) | -0.333R (-0.44…-0.23) | -168.7 | -174.2 | 0.53 |
| current | breakdown | recent | 186 | 22.6% (17–29%) | -0.559R (-0.68…-0.43) | -104.0 | -104.0 | 0.26 |
| current | failed_rally | older | 3249 | 28.1% (27–30%) | -0.378R (-0.42…-0.34) | -1228.4 | -1235.3 | 0.52 |
| current | failed_rally | recent | 1296 | 24.4% (22–27%) | -0.504R (-0.57…-0.44) | -652.8 | -652.8 | 0.41 |
| current | ALL | older | 3755 | 28.2% (27–30%) | -0.372R (-0.41…-0.33) | -1397.1 | -1404.0 | 0.52 |
| current | ALL | recent | 1482 | 24.2% (22–26%) | -0.511R (-0.57…-0.45) | -756.8 | -756.8 | 0.39 |

## Full output
Exit mode adopted: **partial_trail**
Market-state gate adopted: **False**
Shrinkage k adopted: **40**

## All long setups pooled
| Variant | Setup | Period | Cases | Win rate (95%) | Expectancy (95%) | Total R | Max DD (R) | Profit factor |
|---|---|---|---:|---|---|---:|---:|---:|
| fixed | ALL | older | 13172 | 45.2% (44–46%) | +0.085R (+0.06…+0.11) | +1123.9 | -431.4 | 1.16 |
| fixed | ALL | recent | 7944 | 46.1% (45–47%) | +0.128R (+0.10…+0.16) | +1015.1 | -259.0 | 1.25 |
| partial_trail | ALL | older | 11849 | 42.1% (41–43%) | +0.128R (+0.10…+0.16) | +1522.0 | -527.0 | 1.22 |
| partial_trail | ALL | recent | 6981 | 42.5% (41–44%) | +0.175R (+0.14…+0.21) | +1222.9 | -268.6 | 1.29 |
| trail_ema20 | ALL | older | 15749 | 32.0% (31–33%) | +0.057R (+0.04…+0.08) | +900.9 | -399.3 | 1.16 |
| trail_ema20 | ALL | recent | 9322 | 32.5% (32–33%) | +0.102R (+0.07…+0.13) | +948.1 | -257.0 | 1.27 |
| chandelier | ALL | older | 12683 | 37.7% (37–39%) | +0.117R (+0.09…+0.14) | +1488.5 | -527.8 | 1.24 |
| chandelier | ALL | recent | 7560 | 37.1% (36–38%) | +0.150R (+0.11…+0.19) | +1132.5 | -240.4 | 1.29 |

## Market-state gate (under the adopted exit mode)
| Variant | Setup | Period | Cases | Win rate (95%) | Expectancy (95%) | Total R | Max DD (R) | Profit factor |
|---|---|---|---:|---|---|---:|---:|---:|
| partial_trail+gate | ALL | older | 10040 | 41.1% (40–42%) | +0.107R (+0.08…+0.14) | +1078.0 | -497.4 | 1.18 |
| partial_trail+gate | ALL | recent | 6815 | 42.5% (41–44%) | +0.175R (+0.13…+0.21) | +1189.3 | -271.3 | 1.29 |
| partial_trail | ALL | older | 11849 | 42.1% (41–43%) | +0.128R (+0.10…+0.16) | +1522.0 | -527.0 | 1.22 |
| partial_trail | ALL | recent | 6981 | 42.5% (41–44%) | +0.175R (+0.14…+0.21) | +1222.9 | -268.6 | 1.29 |

## Odds shrinkage — calibration error (Brier, lower is better)
| k | Older | Recent | Recent predictions |
|---:|---:|---:|---:|
| 0 | 0.2553 | 0.2551 | 6981 |
| 10 | 0.2542 | 0.2508 | 6981 |
| 20 | 0.2519 | 0.2480 | 6981 |
| 40 | 0.2510 | 0.2462 | 6981 |

## Per setup
| Variant | Setup | Period | Cases | Win rate (95%) | Expectancy (95%) | Total R | Max DD (R) | Profit factor |
|---|---|---|---:|---|---|---:|---:|---:|
| fixed | vcp | older | 1806 | 48.4% (46–51%) | +0.038R (-0.01…+0.09) | +69.3 | -126.9 | 1.08 |
| fixed | vcp | recent | 991 | 50.6% (47–54%) | +0.105R (+0.03…+0.18) | +104.3 | -39.2 | 1.24 |
| fixed | momentum_burst | older | 3701 | 45.2% (44–47%) | +0.159R (+0.11…+0.20) | +587.4 | -155.6 | 1.29 |
| fixed | momentum_burst | recent | 2035 | 44.6% (42–47%) | +0.123R (+0.06…+0.19) | +251.1 | -58.8 | 1.22 |
| fixed | pullback | older | 6424 | 43.7% (42–45%) | +0.066R (+0.03…+0.10) | +425.4 | -357.1 | 1.12 |
| fixed | pullback | recent | 4008 | 44.5% (43–46%) | +0.124R (+0.08…+0.17) | +497.6 | -132.5 | 1.22 |
| fixed | high52 | older | 1241 | 48.8% (46–52%) | +0.034R (-0.02…+0.09) | +41.8 | -72.8 | 1.08 |
| fixed | high52 | recent | 910 | 51.6% (48–55%) | +0.178R (+0.09…+0.26) | +162.0 | -44.2 | 1.47 |
| partial_trail | vcp | older | 1611 | 43.2% (41–46%) | +0.065R (-0.00…+0.13) | +105.2 | -137.7 | 1.11 |
| partial_trail | vcp | recent | 859 | 44.8% (42–48%) | +0.179R (+0.08…+0.28) | +153.9 | -59.3 | 1.31 |
| partial_trail | momentum_burst | older | 3453 | 43.0% (41–45%) | +0.229R (+0.17…+0.29) | +792.3 | -181.1 | 1.39 |
| partial_trail | momentum_burst | recent | 1841 | 41.4% (39–44%) | +0.164R (+0.08…+0.24) | +301.6 | -71.5 | 1.26 |
| partial_trail | pullback | older | 5634 | 40.8% (40–42%) | +0.099R (+0.06…+0.14) | +556.8 | -348.9 | 1.16 |
| partial_trail | pullback | recent | 3466 | 41.8% (40–43%) | +0.177R (+0.12…+0.23) | +613.3 | -118.5 | 1.29 |
| partial_trail | high52 | older | 1151 | 43.8% (41–47%) | +0.059R (-0.02…+0.14) | +67.7 | -67.7 | 1.11 |
| partial_trail | high52 | recent | 815 | 45.8% (42–49%) | +0.189R (+0.07…+0.31) | +154.1 | -60.3 | 1.36 |
| trail_ema20 | vcp | older | 1803 | 35.3% (33–38%) | +0.007R (-0.04…+0.06) | +13.2 | -101.4 | 1.02 |
| trail_ema20 | vcp | recent | 980 | 35.8% (33–39%) | +0.118R (+0.03…+0.21) | +115.2 | -43.4 | 1.30 |
| trail_ema20 | momentum_burst | older | 3702 | 35.9% (34–37%) | +0.176R (+0.12…+0.23) | +651.7 | -128.1 | 1.39 |
| trail_ema20 | momentum_burst | recent | 1994 | 35.1% (33–37%) | +0.115R (+0.03…+0.20) | +229.0 | -107.9 | 1.23 |
| trail_ema20 | pullback | older | 9037 | 29.0% (28–30%) | +0.024R (+0.00…+0.05) | +213.5 | -243.0 | 1.08 |
| trail_ema20 | pullback | recent | 5478 | 29.6% (28–31%) | +0.081R (+0.04…+0.12) | +444.5 | -132.9 | 1.25 |
| trail_ema20 | high52 | older | 1207 | 37.7% (35–40%) | +0.019R (-0.04…+0.08) | +22.5 | -42.5 | 1.05 |
| trail_ema20 | high52 | recent | 870 | 40.5% (37–44%) | +0.183R (+0.08…+0.28) | +159.4 | -32.2 | 1.49 |
| chandelier | vcp | older | 1708 | 39.8% (38–42%) | +0.038R (-0.02…+0.09) | +64.9 | -128.4 | 1.09 |
| chandelier | vcp | recent | 933 | 38.4% (35–42%) | +0.106R (+0.02…+0.19) | +99.1 | -37.9 | 1.25 |
| chandelier | momentum_burst | older | 3558 | 37.9% (36–39%) | +0.215R (+0.15…+0.28) | +764.7 | -193.6 | 1.41 |
| chandelier | momentum_burst | recent | 1935 | 36.2% (34–38%) | +0.119R (+0.04…+0.20) | +229.6 | -83.1 | 1.22 |
| chandelier | pullback | older | 6209 | 36.8% (36–38%) | +0.102R (+0.06…+0.14) | +636.3 | -366.2 | 1.19 |
| chandelier | pullback | recent | 3813 | 36.6% (35–38%) | +0.180R (+0.12…+0.24) | +686.1 | -119.4 | 1.33 |
| chandelier | high52 | older | 1208 | 38.2% (36–41%) | +0.019R (-0.04…+0.07) | +22.7 | -35.6 | 1.05 |
| chandelier | high52 | recent | 879 | 39.6% (36–43%) | +0.134R (+0.04…+0.23) | +117.7 | -38.4 | 1.37 |
