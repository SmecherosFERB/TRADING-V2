"""Out-of-sample periods and walk-forward calibration from per-trade rows (pure functions).

A prediction for a trade uses only trades that had already exited before its signal date, mirroring what the app
would have shown at that time: the symbol's own win rate (last `odds.max_years`, ≥ `odds.min_cases` trades), else
the setup's universe win rate in the same market-state bucket, else all states (≥ `odds.min_setup_cases`).
"""
from __future__ import annotations

from bisect import bisect_left
from collections import defaultdict
from datetime import date, timedelta

import numpy as np

from app.config import get_param
from app.engine.insights import expectancy_ci, wilson

BUCKETS = [("<30", 0.0, 0.30), ("30–40", 0.30, 0.40), ("40–50", 0.40, 0.50), ("50–60", 0.50, 0.60),
           ("60–70", 0.60, 0.70), ("≥70", 0.70, 1.01)]


def agg(rs: list[float]) -> dict:
    n = len(rs)
    wins = sum(1 for r in rs if r > 0)
    return {"n": n, "win_rate": wins / n if n else None, "win_ci": wilson(wins, n),
            "expectancy": float(np.mean(rs)) if n else None, "expectancy_ci": expectancy_ci(rs)}


class _Prefix:
    """Win counts of trades exiting strictly before a date, by binary search."""

    def __init__(self, rows: list[dict], field: str = "win"):
        rows = sorted(rows, key=lambda r: r["exit_date"])
        self.exits = [r["exit_date"] for r in rows]
        vals = [_value(r, field) for r in rows]
        self.wins = np.concatenate([[0.0], np.cumsum(vals)])

    def before(self, day: date) -> tuple[int, float]:
        k = bisect_left(self.exits, day)
        return k, float(self.wins[k])


def _value(r: dict, field: str) -> float:
    return float(r["r"]) if field == "r" else (1.0 if r["r"] > 0 else 0.0)


def brier(pairs: list[tuple[float, bool]]) -> float | None:
    """Mean squared error of probability predictions (0 = perfect)."""
    if not pairs:
        return None
    return float(np.mean([(p - (1.0 if won else 0.0)) ** 2 for p, won in pairs]))


def predict_walk_forward(rows: list[dict], k: float = 0, field: str = "win") -> list[float | None]:
    """Walk-forward prediction per trade: the win rate (field="win") or the expectancy in R (field="r")."""
    p = get_param("odds")
    min_sym, min_set, years = p["min_cases"], p["min_setup_cases"], p["max_years"]
    by_sym: dict[str, list[dict]] = defaultdict(list)
    by_bucket: dict[str, list[dict]] = defaultdict(list)
    for r in rows:
        by_sym[r["symbol"]].append(r)
        if r.get("bucket"):
            by_bucket[r["bucket"]].append(r)
    every = _Prefix(rows, field)
    buckets = {b: _Prefix(v, field) for b, v in by_bucket.items()}
    out: list[float | None] = []
    for t in rows:
        day = t["signal_date"]
        horizon = day - timedelta(days=365 * years)
        own = [r for r in by_sym[t["symbol"]] if r["exit_date"] < day and r["signal_date"] >= horizon]
        sym_wr = sum(_value(r, field) for r in own) / len(own) if own else None
        if k <= 0 and len(own) >= min_sym:
            out.append(sym_wr)
            continue
        uni = None
        for pre in ([buckets[t["bucket"]]] if t.get("bucket") in buckets else []) + [every]:
            n, w = pre.before(day)
            if n >= min_set:
                uni = w / n
                break
        if k > 0 and uni is not None:
            wt = len(own) / (len(own) + k) if own else 0.0
            out.append(wt * sym_wr + (1 - wt) * uni if own else uni)
        elif k > 0 and len(own) >= min_sym:
            out.append(sym_wr)
        else:
            out.append(uni)
    return out


def calibration(pairs: list[tuple[float, bool]]) -> list[dict]:
    out = []
    for name, lo, hi in BUCKETS:
        sel = [(p, won) for p, won in pairs if lo <= p < hi]
        if not sel:
            continue
        wins = sum(1 for _, won in sel if won)
        out.append({"bucket": name, "n": len(sel), "predicted": float(np.mean([p for p, _ in sel])),
                    "actual": wins / len(sel), "ci": wilson(wins, len(sel))})
    return out


def periods(rows: list[dict], today: date, recent_years: int) -> dict:
    cutoff = date(today.year - recent_years, today.month, min(today.day, 28 if today.month == 2 else today.day))
    return {"cutoff": cutoff.isoformat(),
            "older": agg([r["r"] for r in rows if r["signal_date"] < cutoff]),
            "recent": agg([r["r"] for r in rows if r["signal_date"] >= cutoff])}


def build_validation(rows: list[dict], today: date, recent_years: int, k: float = 0) -> dict:
    preds = predict_walk_forward(rows, k)
    pairs = [(p, r["r"] > 0) for p, r in zip(preds, rows, strict=True) if p is not None]
    return {"periods": periods(rows, today, recent_years), "calibration": calibration(pairs),
            "n_trades": len(rows), "n_predicted": len(pairs)}
