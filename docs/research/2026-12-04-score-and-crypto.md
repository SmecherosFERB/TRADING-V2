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
  higher. Thresholds (Confirmed 70, Watch 50) unchanged.
- **Crypto exits / gate / shrinkage:** the same rule as the stock strategy lab. A variant replaces the mode crypto uses
  today (partial_trail) only with higher expectancy in both periods and a recent total R that is not lower. The k with
  the lowest recent Brier score is used.
- Only trades the app could have acted on are scored (walk-forward history expectancy above 0, or no history yet).

How the score parts are rebuilt for each trade, as of its signal date:
- **Setup quality:** as live.
- **Relative strength:** the 63-day return percentile across the universe that day.
- **History:** the walk-forward blended expectancy, k = 40.
- **Liquidity:** 20-day dollar volume.
- **Market:** a *proxy*, the benchmark's 4-point trend score. Breadth, VIX and funding history are not available.
- **Sentiment:** 0, because it has no history.

## 1. Stocks: the score does not pick better trades

| | Older (9,518 trades) | Recent (6,495 trades) |
|---|---|---|
| Score ≥ 70 | +0.066R, 40.1% wins | +0.124R, 41.3% wins |
| Score 50–69 | +0.109R, 40.9% wins | +0.193R, 42.9% wins |
| Score < 50 | +0.188R (550 trades) | +0.617R (83 trades) |
| Rank correlation, score vs R | +0.008 | +0.021 |

Per part (top-minus-bottom quintile expectancy, older / recent):
- **Setup quality:** +0.015R / −0.037R. Its rank correlation is slightly positive (+0.04 / +0.05), but the quintiles
  are flat.
- **Relative strength:** −0.006R / −0.019R. The rank correlation is slightly positive and the quintiles are flat.
- **History:** −0.237R / −0.113R. It **predicts backwards**: trades whose history looked best did worst. This is the
  same mean reversion that made the symbol odds anti-calibrated before shrinkage. With k = 40 it is weaker, but still
  there.
- **Liquidity:** every stock in this universe is liquid enough for full points, so it cannot rank anything.
- **Market proxy:** +0.051R / −0.149R. It is inconsistent between periods.

**Pre-registered test:** fitted weights setup 23 / market 77 (everything else 0). Recent top 30%: +0.132R vs +0.115R
(better), but rank correlation +0.001 vs +0.021 (worse). **Not adopted. Stock weights stay 30/20/25/10/15.**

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

| | Older (2,090 trades) | Recent (3,206 trades) |
|---|---|---|
| Score ≥ 70 | +0.506R | +0.171R |
| Score 50–69 | +0.491R | +0.211R |
| Score < 50 | +0.279R | +0.437R |

Per part (older / recent spread):
- setup quality: −0.014R / −0.250R
- relative strength: −0.077R / −0.395R
- history: −0.297R / +0.294R
- liquidity: −0.192R / −0.450R
- market proxy: +0.527R / +0.099R. **Only the market part predicted results in both periods.**

**Pre-registered test:** the fitted weights put all 100 points on the market part. Recent top 30%: +0.310R vs +0.129R;
rank correlation +0.008 vs +0.002. Both conditions pass, so **the weights are adopted for crypto only**: market regime 100,
everything else 0.

Honest reading:
- Both rank correlations are near zero. What the new weights really do is **favour crypto signals that come in a
  strong market**: the top 30% by market trend earned more than twice as much.
- Live, the market part uses the full crypto regime score (BTC trend, alt breadth, dominance, funding), not the BTC
  trend proxy measured here.
- On a given day, every crypto signal now gets the same score (the regime score). The score no longer ranks crypto
  signals against each other; the portfolio limits keep their order of arrival.
- You can change all of this in **Admin → Settings → Scoring** ("Crypto weight: …").

## Caveats
- **Survivorship:** today's top 100 coins and today's stocks only, so absolute numbers are optimistic. Crypto
  survivorship is severe: dead coins are missing.
- **The market part is a proxy,** and sentiment is not measured.
- **Live tracked signals remain the real test** (Stats → Can I trust the numbers?).
