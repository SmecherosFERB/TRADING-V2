"""The four extra checks for QQQ intraday momentum, fixed in the new-edges spec before they were run.

Usage:  uv run python scripts/intraday_checks.py --bars DIR --unseen DIR --etfs DIR [--json out.json]
--unseen holds the months 2007-04 → 2011-03, when the fund's ticker was QQQQ.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pandas as pd  # noqa: E402

from app.engine.intraday import DECISIONS  # noqa: E402
from scripts.edge_stats import bill_returns, line, parts, stats  # noqa: E402
from scripts.intraday_lab import COST, backtest, load  # noqa: E402

RENAMED = pd.Timestamp("2011-03-23")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    for x in ("bars", "unseen", "etfs"):
        ap.add_argument(f"--{x}", type=Path, required=True)
    ap.add_argument("--json", type=Path)
    a = ap.parse_args()
    rf, out = bill_returns(a.etfs), {}

    def run(bars: pd.DataFrame, cost: float = COST, **kw) -> pd.Series:
        r = backtest(bars, 1.0, cost, **kw)["ret"]
        return r + rf.reindex(r.index).fillna(0.0)

    old = load(a.unseen, "QQQQ")
    r = run(old)
    r = r[r.index < RENAMED]
    ex = r - rf.reindex(r.index).fillna(0.0)
    s, s2 = stats(r, rf, 252), stats(run(old, COST * 2).loc[:RENAMED], rf, 252)
    trimmed = stats(r.drop(ex.nlargest(10).index), rf, 252)
    out["unseen"] = {"x1": s, "x2": s2, "without_best_10": trimmed, "from": str(r.index[0].date()), "to": str(r.index[-1].date()),
                     "by_year": {int(y): round(float(v), 4) for y, v in ex.groupby(ex.index.year).sum().items()}}
    c1 = s["sharpe"] >= 0.5 and trimmed["sharpe"] >= 0.3
    print(f"1 unseen {out['unseen']['from']} → {out['unseen']['to']}: Sharpe {s['sharpe']:.2f} (t {s['t']:.1f}), {s['cagr'] * 100:+.1f}% a year, "
          f"worst drop {s['dd'] * 100:.1f}%; ×2 {s2['sharpe']:.2f}; without its best 10 days {trimmed['sharpe']:.2f} → {'PASS' if c1 else 'fail'}\n"
          f"  by year {out['unseen']['by_year']}")

    bars = load(a.bars, "QQQ")
    good = lambda p: p["older"]["sharpe"] >= 0.5 and p["recent"]["sharpe"] >= 0.5   # noqa: E731
    late = parts(run(bars, late=1), rf, 252)
    c2 = good(late)
    print(line("2 filled 1 minute late", late), "→", "PASS" if c2 else "fail")
    print(line("  5 minutes late (info)", parts(run(bars, late=5), rf, 252)))
    near = {"window 10": {"window": 10}, "window 20": {"window": 20}, "window 30": {"window": 30},
            "10 minutes later": {"decisions": tuple(m + 10 for m in DECISIONS)}, "15 minutes later": {"decisions": tuple(m + 15 for m in DECISIONS)}}
    res = {k: parts(run(bars, **kw), rf, 252) for k, kw in near.items()}
    for k, p in res.items():
        print(line(f"3 {k}", p), "→", "ok" if good(p) else "no")
    n = sum(map(good, res.values()))
    print(f"3 nearby settings: {n} of {len(res)} → {'PASS' if n >= 4 else 'fail'}")

    daily = pd.read_parquet(a.etfs / "stocks" / "QQQ.parquet")["close"] if (a.etfs / "stocks" / "QQQ.parquet").exists() else None
    c4 = None
    if daily is not None:
        last = bars["close"].groupby(bars.index.tz_localize(None).normalize()).last().pct_change()
        diff = (last - daily.pct_change()).dropna()
        c4 = bool(diff.abs().median() < 0.001)
        print(f"4 daily moves against the other source: median difference {diff.abs().median() * 100:.3f}%, 99th percentile "
              f"{diff.abs().quantile(.99) * 100:.2f}%, {len(diff)} days → {'PASS' if c4 else 'fail'}")
    for t in ("IWM", "DIA", "SMH"):
        r = backtest(load(a.bars, t), 1.0, COST)["ret"]
        print(line(f"info {t}", parts(r + rf.reindex(r.index).fillna(0.0), rf, 252)))
    out |= {"late": late, "nearby": res, "checks": {"unseen": c1, "late": c2, "nearby": n >= 4, "data": c4}}
    print("all checks:", out["checks"])
    if a.json:
        a.json.write_text(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
