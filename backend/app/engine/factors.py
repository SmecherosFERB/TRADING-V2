"""Factor test (design: docs/superpowers/specs/2026-12-12-upgrade-program-design.md, U7).

Does a per-trade number (a score part, the total score, liquidity …) predict how the trade turns out?
- Monthly information coefficient (IC): the Spearman rank correlation between the number and the trades' R among the
  trades signalled that month (months with at least 10 trades). Its mean and t-statistic (mean ÷ (sd ÷ √months)).
- Average R of the top and the bottom quintile by the number.
Rule (fixed before any run): it "predicts" only if the mean IC is > 0 with t ≥ 2 in BOTH periods AND the top
quintile's average R beats the bottom's in both periods.
"""
from __future__ import annotations

import math
from collections import defaultdict
from datetime import date

import pandas as pd

MIN_PER_MONTH = 10


def _period(rows: list[dict], key: str) -> dict:
    by_month: dict[tuple[int, int], list[dict]] = defaultdict(list)
    for r in rows:
        if r.get(key) is not None and r.get("r") is not None:
            by_month[(r["signal_date"].year, r["signal_date"].month)].append(r)
    ics = []
    for items in by_month.values():
        if len(items) < MIN_PER_MONTH:
            continue
        x = pd.Series([float(i[key]) for i in items]).rank()
        y = pd.Series([float(i["r"]) for i in items]).rank()
        if x.nunique() > 1 and y.nunique() > 1:
            ics.append(float(x.corr(y)))
    n = len(ics)
    mean = sum(ics) / n if n else None
    sd = (sum((v - mean) ** 2 for v in ics) / (n - 1)) ** 0.5 if n > 1 else None
    t = mean / (sd / math.sqrt(n)) if n > 1 and sd else None
    valid = [r for r in rows if r.get(key) is not None and r.get("r") is not None]
    top = bottom = None
    if len(valid) >= 25:
        s = pd.Series([float(r[key]) for r in valid]).rank(method="first")
        q = pd.qcut(s, 5, labels=False)
        rs = pd.Series([float(r["r"]) for r in valid])
        top, bottom = float(rs[q == 4].mean()), float(rs[q == 0].mean())
    return {"months": n, "ic": mean, "t": t, "top_r": top, "bottom_r": bottom, "n": len(valid)}


def factor_test(rows: list[dict], key: str, cut: date) -> dict:
    old = _period([r for r in rows if r["signal_date"] < cut], key)
    rec = _period([r for r in rows if r["signal_date"] >= cut], key)
    ok = all(p["ic"] is not None and p["ic"] > 0 and p["t"] is not None and p["t"] >= 2
             and p["top_r"] is not None and p["bottom_r"] is not None and p["top_r"] > p["bottom_r"] for p in (old, rec))
    return {"older": old, "recent": rec, "predicts": ok}
