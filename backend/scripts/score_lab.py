"""Score lab: does the 0–100 score (and each of its parts) predict how trades turn out?

Usage:  uv run python scripts/score_lab.py --bars ../data/bars [--market stocks|crypto] [--out report.md]

Every historical trade (live exit mode, enabled long setups) gets its score parts rebuilt as of its signal date, without
look-ahead: setup quality; relative strength (63-day return percentile across the universe that day); history (the
walk-forward blended expectancy the app would have shown); liquidity (20-day dollar volume); market (proxy: benchmark
trend score). Sentiment has no history (0). Only trades the app could have acted on are scored: history expectancy
above 0 (or no history yet) AND a market reading of at least 40 (below that the regime blocks long entries).

New weights follow the pre-registered rule in docs/superpowers/specs/2026-12-04-score-and-crypto-lab-design.md: fitted
on the older years only (∝ positive top-minus-bottom-quintile expectancy spread, whole numbers summing to 100) and
adopted only if, in the recent years, the top 30% by the new score has higher expectancy than the top 30% by today's
score AND the new score's rank correlation with R is higher.
"""
from __future__ import annotations

import argparse
import math
import sys
from collections import defaultdict
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.config import get_param  # noqa: E402
from app.engine.setups.base import clean  # noqa: E402
from app.engine.validation import predict_walk_forward  # noqa: E402
from app.indicators import clamp, sma  # noqa: E402
from app.store import BarStore  # noqa: E402
from scripts.strategy_lab import LONG_SETUPS, _symbols, cutoff_for, run_lab  # noqa: E402

ENTRIES_MIN = 40  # regime_common.classify: below 40 the regime allows no new long entries
COMPONENTS = ["setup", "relative_strength", "history", "liquidity", "regime"]
LABEL = {"setup": "Setup quality", "relative_strength": "Relative strength", "history": "History (walk-forward)",
         "liquidity": "Liquidity", "regime": "Market (benchmark trend proxy)", "score": "Total score"}


# ---------- pure helpers ----------

def quintiles(values: list[float]) -> list[int]:
    """Group index 0 (lowest) … 4 (highest) by rank; equal values always share a group (groups can be unequal)."""
    s = pd.Series(values, dtype=float)
    ranks = s.rank(method="average")
    if s.nunique() < 2:
        return [0] * len(s)
    g = pd.qcut(ranks, 5, labels=False, duplicates="drop")
    return [int(x) for x in g]


def _spread(values: list[float], rs: list[float]) -> tuple[float, list[dict]]:
    g = quintiles(values)
    by: dict[int, list[float]] = defaultdict(list)
    for gi, r in zip(g, rs, strict=True):
        by[gi].append(r)
    table = [{"group": gi, "n": len(v), "expectancy": float(np.mean(v)), "win_rate": sum(1 for r in v if r > 0) / len(v)}
             for gi, v in sorted(by.items())]
    if len(table) < 2:
        return 0.0, table
    return table[-1]["expectancy"] - table[0]["expectancy"], table


def round_to_total(raw: dict[str, float], total: int = 100) -> dict[str, int]:
    """Largest-remainder rounding to whole numbers summing to `total` (ties: earlier keys first)."""
    s = sum(raw.values())
    exact = {k: v / s * total for k, v in raw.items()}
    out = {k: math.floor(v) for k, v in exact.items()}
    left = total - sum(out.values())
    for k in sorted(exact, key=lambda k: (-(exact[k] - out[k]), list(raw).index(k)))[:left]:
        out[k] += 1
    return out


def fit_weights(rows: list[dict], total: int = 100) -> dict[str, int] | None:
    """Weights ∝ each part's positive top-minus-bottom-quintile expectancy spread; None if no part has one."""
    rs = [r["r"] for r in rows]
    spreads = {c: max(_spread([r["u"][c] for r in rows], rs)[0], 0.0) for c in COMPONENTS}
    if sum(spreads.values()) <= 0:
        return None
    return round_to_total(spreads, total)


def score(rows: list[dict], weights: dict[str, float]) -> list[float]:
    return [sum(r["u"][c] * weights[c] for c in COMPONENTS) for r in rows]


def top_expectancy(rows: list[dict], scores: list[float], share: float = 0.3) -> float | None:
    """Mean R of the top `share` of trades by score (ties at the cut-off included)."""
    if not rows:
        return None
    k = max(1, math.ceil(share * len(rows)))
    cut = sorted(scores, reverse=True)[k - 1]
    sel = [r["r"] for r, s in zip(rows, scores, strict=True) if s >= cut]
    return float(np.mean(sel))


def rank_corr(x: list[float], y: list[float]) -> float | None:
    """Spearman rank correlation (average ranks for ties); None when either side is constant."""
    a, b = pd.Series(x, dtype=float).rank(), pd.Series(y, dtype=float).rank()
    if a.nunique() < 2 or b.nunique() < 2:
        return None
    return float(np.corrcoef(a, b)[0, 1])


def adopt_weights(recent: list[dict], current: dict, new: dict | None) -> tuple[bool, dict]:
    """Pre-registered test on the recent years: higher top-30% expectancy AND higher rank correlation with R."""
    rs = [r["r"] for r in recent]

    def m(w):
        s = score(recent, w)
        return {"top30": top_expectancy(recent, s), "rank_corr": rank_corr(s, rs)}

    cur = m(current)
    if new is None:
        return False, {"current": cur, "new": None}
    nw = m(new)
    ok = (nw["top30"] is not None and cur["top30"] is not None and nw["top30"] > cur["top30"]
          and nw["rank_corr"] is not None and (cur["rank_corr"] is None or nw["rank_corr"] > cur["rank_corr"]))
    return ok, {"current": cur, "new": nw}


# ---------- rebuilding the score parts ----------

def _closes(store: BarStore, market: str, symbols: list[str]) -> pd.DataFrame:
    cols = {}
    for s in symbols:
        b = store.load(market, s)
        if b is not None and len(b) >= 220:
            cols[s] = clean(b)["close"]
    return pd.DataFrame(cols).sort_index()


def _trend_series(bench: pd.DataFrame | None) -> pd.Series | None:
    """regime_common.trend_score for every date (4 × 25 points), NaN before 220 bars."""
    if bench is None or len(bench) < 220:
        return None
    c = clean(bench)["close"]
    s50, s200 = sma(c, 50), sma(c, 200)
    pts = ((c > s50).astype(int) + (c > s200).astype(int) + (s50 > s200).astype(int)
           + (s200 > s200.shift(20)).astype(int)) * 25.0
    pts[np.arange(len(c)) < 219] = np.nan
    return pts


def build_rows(store: BarStore, market: str, setups: list[str], benchmark: str, today: date | None = None) -> list[dict]:
    """Every simulated trade with its score parts `u` (each 0…1) as of its signal date."""
    _rows, trades = run_lab(store, market, setups, {"live": {}}, today=today, benchmark=benchmark)
    ts = trades["live"]
    closes = _closes(store, market, _symbols(store, market, benchmark))
    lookback = get_param("scoring.rs_lookback")
    rs_pct = (closes / closes.shift(lookback) - 1).rank(axis=1, pct=True)
    trend = _trend_series(store.load(market, benchmark))
    liq = get_param(f"scoring.liquidity.{market}")
    k = get_param("odds.shrink_k", market)
    by_setup: dict[str, list[dict]] = defaultdict(list)
    for t in ts:
        by_setup[t["setup"]].append(t)
    out = []
    for group in by_setup.values():
        group = sorted(group, key=lambda t: t["signal_date"])
        for t, exp in zip(group, predict_walk_forward(group, k, field="r"), strict=True):
            if exp is not None and exp <= 0:
                continue  # the app would have said No buy
            day = pd.Timestamp(t["signal_date"])
            tr = trend.asof(day) if trend is not None else None
            if tr is None or pd.isna(tr) or tr < ENTRIES_MIN:
                continue  # no market reading, or the regime would block long entries (No buy) — not acted on
            rs = rs_pct[t["symbol"]].get(day) if t["symbol"] in rs_pct else None
            u = {"setup": float(t["quality"]),
                 "relative_strength": 0.0 if rs is None or pd.isna(rs) else float(rs),
                 "history": 0.0 if exp is None else clamp((exp + 0.2) / 0.8, 0, 1),
                 "liquidity": clamp((t["dollar_volume"] - liq["zero"]) / (liq["full"] - liq["zero"]), 0, 1),
                 "regime": float(tr) / 100}
            out.append({**t, "hist_exp": exp, "u": u})
    return sorted(out, key=lambda t: t["signal_date"])


# ---------- report ----------

def _fmt_q(table: list[dict]) -> str:
    """Groups low → high with their share of trades (tied values stay together, so there can be fewer than 5)."""
    total = sum(g["n"] for g in table) or 1
    return " · ".join(f"G{g['group'] + 1} ({g['n'] / total * 100:.0f}%): {g['expectancy']:+.3f}R / "
                      f"{g['win_rate'] * 100:.0f}%" for g in table)


def analyse(rows: list[dict], cut: date, current: dict[str, int]) -> dict:
    older = [r for r in rows if r["signal_date"] < cut]
    recent = [r for r in rows if r["signal_date"] >= cut]
    parts = {}
    for name, part in (("older", older), ("recent", recent)):
        rs = [r["r"] for r in part]
        per = {}
        for c in COMPONENTS + ["score"]:
            vals = score(part, current) if c == "score" else [r["u"][c] for r in part]
            sp, table = _spread(vals, rs) if part else (0.0, [])
            per[c] = {"spread": sp, "table": table, "rank_corr": rank_corr(vals, rs) if part else None}
        s = score(part, current)
        bands = {}
        for label, lo, hi in (("≥70", 70, 1e9), ("50–69", 50, 70), ("<50", -1e9, 50)):
            sel = [r["r"] for r, v in zip(part, s, strict=True) if lo <= v < hi]
            bands[label] = {"n": len(sel), "expectancy": float(np.mean(sel)) if sel else None,
                            "win_rate": sum(1 for r in sel if r > 0) / len(sel) if sel else None}
        parts[name] = {"n": len(part), "components": per, "bands": bands}
    new = fit_weights(older)
    ok, test = adopt_weights(recent, current, new)
    return {"periods": parts, "fitted": new, "adopted": ok, "test": test, "current": current}


def render(res: dict, market: str) -> str:
    cur, new = res["current"], res["fitted"]
    lines = [f"# Score lab — {market}", "",
             f"Trades scored: older {res['periods']['older']['n']}, recent {res['periods']['recent']['n']}", "",
             "## What each part predicts (expectancy and win rate by group, low → high)", "",
             "Groups are quintiles by rank; tied values stay in one group, so lumpy parts have fewer groups.", ""]
    for p in ("older", "recent"):
        lines += [f"### {p.capitalize()} years", "", "| Part | Top − bottom group | Rank corr. with R | Groups (share of trades) |",
                  "|---|---:|---:|---|"]
        for c in COMPONENTS + ["score"]:
            d = res["periods"][p]["components"][c]
            rc = f"{d['rank_corr']:+.3f}" if d["rank_corr"] is not None else "n/a"
            lines.append(f"| {LABEL[c]} | {d['spread']:+.3f}R | {rc} | {_fmt_q(d['table'])} |")
        lines += ["", "| Score band (today's weights) | Trades | Expectancy | Win rate |", "|---|---:|---:|---:|"]
        for b, d in res["periods"][p]["bands"].items():
            ex = f"{d['expectancy']:+.3f}R" if d["expectancy"] is not None else "n/a"
            wr = f"{d['win_rate'] * 100:.1f}%" if d["win_rate"] is not None else "n/a"
            lines.append(f"| {b} | {d['n']} | {ex} | {wr} |")
        lines.append("")
    t = res["test"]

    def fm(m, key):
        return f"{m[key]:+.3f}" if m and m[key] is not None else "n/a"

    lines += ["## Pre-registered weight test (fitted on older years, judged on recent years)", "",
              "| Weights | " + " | ".join(LABEL[c] for c in COMPONENTS) + " | Top 30% expectancy (recent) | Rank corr. (recent) |",
              "|---|" + "---:|" * (len(COMPONENTS) + 2),
              "| Today | " + " | ".join(str(cur[c]) for c in COMPONENTS) + f" | {fm(t['current'], 'top30')}R | {fm(t['current'], 'rank_corr')} |"]
    if new:
        lines.append("| Fitted | " + " | ".join(str(new[c]) for c in COMPONENTS) + f" | {fm(t['new'], 'top30')}R | {fm(t['new'], 'rank_corr')} |")
    else:
        lines.append("| Fitted | no part had a positive spread in the older years — nothing to fit |")
    lines += ["", f"New weights adopted: **{res['adopted']}**"]
    return "\n".join(lines)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--bars", required=True)
    ap.add_argument("--market", default="stocks", choices=["stocks", "crypto"])
    ap.add_argument("--out", default=None)
    ap.add_argument("--weights", default=None,
                    help="baseline weights setup,relative_strength,history,liquidity,regime (default: current setting)")
    a = ap.parse_args()
    store = BarStore(Path(a.bars))
    base = (dict(zip(COMPONENTS, (int(x) for x in a.weights.split(",")), strict=True)) if a.weights
            else dict(get_param("scoring.weights", a.market)))
    bench = "SPY" if a.market == "stocks" else "BTC"
    today = date.today()
    rows = build_rows(store, a.market, LONG_SETUPS, bench, today=today)
    res = analyse(rows, cutoff_for(today, get_param("validation.recent_years")), base)
    text = render(res, a.market)
    print(text)
    if a.out:
        Path(a.out).write_text(text + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
