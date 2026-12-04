# Score lab and crypto lab

Date: 2026-12-04 · Tools: `backend/scripts/score_lab.py`, `backend/scripts/strategy_lab.py --market crypto` ·
Split: older years vs the last 3 years (from 2023-12-04) · Design and pre-registered rules:
[docs/superpowers/specs/2026-12-04-score-and-crypto-lab-design.md](../superpowers/specs/2026-12-04-score-and-crypto-lab-design.md)

Data: stocks: 317 US large/mid caps, 10 years, benchmark SPY. Crypto: today's top 100 by market cap (CoinGecko), daily
bars from the Binance public mirror (Aug 2017 → Dec 2026); 94 coins had enough history (≥ 220 days); benchmark BTC.

## Rules fixed before the run
- **Score weights:** fitted on the older years only, each part's weight ∝ its positive top-minus-bottom-quintile
  expectancy spread (whole numbers summing to 100); adopted only if, in the recent years, the top 30% of trades by the
  new score has higher expectancy than the top 30% by today's score **and** the new score's rank correlation with R is
  higher. Thresholds (Confirmed 70, Watch 50) unchanged. The baseline for both markets is 30/20/25/10/15.
- **Crypto exits / gate / shrinkage:** the same rule as the stock strategy lab. A variant replaces the mode crypto used
  (partial_trail) only with higher expectancy in both periods and a recent total R that is not lower. The k with the
  lowest recent Brier score is used.
- **Only trades the app could have acted on are scored:**
  - walk-forward history expectancy above 0, or no history yet;
  - **and** a market reading of at least 40. Below 40 the regime blocks long entries (No buy).

How the score parts are rebuilt for each trade, as of its signal date:
- **Setup quality:** as live.
- **Relative strength:** the 63-day return percentile across the universe that day.
- **History:** the walk-forward blended expectancy, k = 40.
- **Liquidity:** 20-day dollar volume.
- **Market:** a *proxy*, the benchmark's 4-point trend score (0/25/50/75/100). Breadth, VIX, funding and
  dominance history are not available.
- **Sentiment:** 0, because it has no history.

Groups with tied values stay together, so a lumpy part (the market proxy has only 3 values above the gate, and
liquidity is mostly capped) has fewer than 5 "quintiles".

> Correction: a first run forgot the regime gate and compared crypto against weights that had just been changed. It
> adopted "crypto score = market only". The independent review caught this. The corrected run below does not adopt it.

## 1. Stocks: the score does not pick better trades

| | Older (8,500 trades) | Recent (6,465 trades) |
|---|---|---|
| Score ≥ 70 | +0.067R, 40.1% wins | +0.123R, 41.2% wins |
| Score 50–69 | +0.139R, 42.0% wins | +0.188R, 42.7% wins |
| Score < 50 | +0.195R (253 trades) | +0.510R (74 trades) |
| Rank correlation, score vs R | +0.008 | +0.026 |

Per part (top-minus-bottom group expectancy, older / recent):
- **Setup quality:** +0.015R / −0.028R. Its rank correlation is slightly positive (+0.04 / +0.05), but the groups
  are flat.
- **Relative strength:** −0.006R / −0.006R. The rank correlation is slightly positive and the groups are flat.
- **History:** −0.245R / −0.116R. It **predicts backwards**: trades whose history looked best did worst. This is the
  same mean reversion that made the symbol odds anti-calibrated before shrinkage. With k = 40 it is weaker, but still
  there.
- **Liquidity:** every stock in this universe is liquid enough for full points, so it cannot rank anything.
- **Market proxy:** +0.021R / −0.131R. It is inconsistent between periods.

**Pre-registered test:** fitted weights setup 42 / market 58 (everything else 0). Recent top 30%: +0.135R vs +0.116R
(better), but rank correlation +0.010 vs +0.026 (worse). **Not adopted. Stock weights stay 30/20/25/10/15.**

What this means: on stocks the score is close to noise for *ranking* signals. A Confirmed (≥ 70) stock signal has not
historically done better than a Watch one. The value of a signal comes from the setup and the exit rule (positive
expectancy overall), not from its score. Do not read a score of 85 as "better than 65".

## 2. Crypto strategy lab

| Exit rule (all long setups) | Older: expectancy / total R | Recent: expectancy / total R |
|---|---|---|
| fixed | +0.156R / +306 | −0.022R / −61 |
| partial_trail (used before) | +0.435R / +732 | +0.077R / +185 |
| **trail_ema20** | **+0.478R / +1,109** | **+0.211R / +701** |
| chandelier | +0.451R / +828 | +0.037R / +99 |

- **Exit rule for crypto → `trail_ema20`** (sell on a close below EMA20, no fixed target, at most 40 days). It beat
  partial_trail in both periods. The win rate is low (26–29%): many small losses, few large winners, which suits
  crypto's trending moves. In the recent period it lifted momentum burst (+0.22R → +0.34R), pullback (−0.23R → +0.01R)
  and the 52-week high (−0.02R → +0.39R). Stocks keep partial_trail.
- **Market-state gate:** not adopted (it lowered older-period expectancy and left the recent period unchanged).
- **Shrinkage:** k = 40 had the lowest recent Brier score (0.1925 vs 0.1954 at k = 0). This is the same as today, so
  nothing changes.
- On crypto, pullback has no recent edge (+0.01R) and VCP is rare (23 recent cases).

## 3. Crypto score lab (with the new exit rule)

| | Older (1,662 trades) | Recent (2,679 trades) |
|---|---|---|
| Score ≥ 70 | +0.551R | +0.161R |
| Score 50–69 | +0.556R | +0.242R |
| Score < 50 | +0.371R (82 trades) | +2.243R (86 trades, a few huge winners) |
| Rank correlation, score vs R | −0.017 | −0.015 |

Per part (older / recent spread):
- setup quality: −0.088R / −0.463R
- relative strength: −0.210R / −0.533R
- history: −0.132R / +0.133R
- liquidity: −0.199R / −0.558R
- market proxy: +0.479R / +0.131R

On crypto, no part ranks trades reliably. The top groups by quality, relative strength and liquidity did *worse*
recently, and the market proxy's edge shrank sharply.

**Pre-registered test:** the fitted weights put all 100 points on the market part. Recent top 30%: +0.310R vs
+0.175R (better), but rank correlation −0.021 vs −0.015 (worse). **Not adopted.** Crypto keeps 30/20/25/10/15. It is
a separate setting now ("Crypto weight: …" in Admin → Settings → Scoring), so changing the stock weights does not
change crypto.

## Caveats
- **Survivorship:** today's top 100 coins and today's stocks only, so absolute numbers are optimistic. Crypto
  survivorship is severe: dead coins are missing.
- **The market part is a proxy,** and sentiment is not measured.
- **Live tracked signals remain the real test** (Stats → Can I trust the numbers?).
