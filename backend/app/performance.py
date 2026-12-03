"""Portfolio-style performance of tracked signals (quantstats), assuming every signal was taken at its stored risk."""
from __future__ import annotations

import os
import re
import tempfile

import pandas as pd

MIN_TRADES = 5


def _qs():
    import matplotlib

    matplotlib.use("Agg")
    import quantstats as qs  # slow import (~5 s): only when Stats asks for it

    return qs


def daily_returns(rows: list[dict], fallback_risk_pct: float) -> pd.Series:
    """Business-day returns: each closed trade adds r × effective risk % on its exit date; days without exits are 0."""
    if not rows:
        return pd.Series(dtype=float)
    vals: dict[pd.Timestamp, float] = {}
    for r in rows:
        risk = ((r.get("sizing") or {}).get("effective_risk_pct") or fallback_risk_pct) / 100
        day = pd.Timestamp(r["exit_date"])
        vals[day] = vals.get(day, 0.0) + float(r["r"]) * risk
    s = pd.Series(vals).sort_index()
    full = pd.bdate_range(s.index[0], s.index[-1])
    return s.reindex(full.union(s.index), fill_value=0.0)


def _streak(rs: list[float], win: bool) -> int:
    best = cur = 0
    for r in rs:
        cur = cur + 1 if (r > 0) == win else 0
        best = max(best, cur)
    return best


def performance(rows: list[dict], fallback_risk_pct: float) -> dict:
    n = len(rows)
    if n < MIN_TRADES:
        return {"enough": False, "n": n}
    qs = _qs()
    ret = daily_returns(rows, fallback_risk_pct)
    rs = [float(r["r"]) for r in sorted(rows, key=lambda r: r["exit_date"])]
    gains, losses = sum(r for r in rs if r > 0), -sum(r for r in rs if r < 0)
    monthly = (1 + ret).groupby(ret.index.to_period("M")).prod() - 1

    def num(x):
        x = float(x)
        return None if pd.isna(x) or x in (float("inf"), float("-inf")) else x

    return {"enough": True, "n": n, "total_return": num(qs.stats.comp(ret)),
            "max_drawdown": num(qs.stats.max_drawdown(ret)), "sharpe": num(qs.stats.sharpe(ret)),
            "sortino": num(qs.stats.sortino(ret)), "profit_factor": gains / losses if losses else None,
            "win_streak": _streak(rs, True), "loss_streak": _streak(rs, False), "best_r": max(rs), "worst_r": min(rs),
            "monthly": [{"month": str(k), "ret": float(v)} for k, v in monthly.items()]}


def report_html(rows: list[dict], fallback_risk_pct: float, title: str = "TRADING-V2 tracked signals") -> str:
    qs = _qs()
    ret = daily_returns(rows, fallback_risk_pct)
    fd, path = tempfile.mkstemp(suffix=".html")
    os.close(fd)
    try:
        qs.reports.html(ret, benchmark=None, output=path, title=title, download_filename=path)
        with open(path, encoding="utf-8") as f:
            html = f.read()
    finally:
        os.unlink(path)
    # the template loads a favicon from a third-party site; drop any auto-loaded external resource
    return re.sub(r"<(?:link|script|img)\b[^>]*(?:href|src)=[\"']?https?://[^>]*>(?:\s*</script>)?", "", html,
                  flags=re.I)
