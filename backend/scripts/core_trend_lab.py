"""Crypto core trend lab: BTC/ETH trend-with-cash vs buy-and-hold, older years vs the last 3.

Usage:  uv run python scripts/core_trend_lab.py --bars ../data/bars [--out report.md]
Rule fixed in docs/superpowers/specs/2026-12-04-crypto-core-trend-design.md: adopted only if, in BOTH periods, the
trend has a higher Sharpe, a smaller maximum drawdown and a positive CAGR.
"""
from __future__ import annotations

import argparse
import sys
from datetime import date
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.config import get_param  # noqa: E402
from app.engine.core_trend import backtest, perf_stats, target_weights  # noqa: E402
from app.engine.setups.base import clean  # noqa: E402
from app.store import BarStore  # noqa: E402
from scripts.strategy_lab import cutoff_for  # noqa: E402

COINS = ("BTC", "ETH")


def run(closes: dict[str, pd.Series], cut: date) -> dict:
    tw = target_weights(closes).dropna()
    hold_t = pd.DataFrame({n: 1 / len(closes) for n in closes}, index=tw.index)
    first_of_month = pd.DatetimeIndex([d for i, d in enumerate(tw.index) if i == 0 or d.month != tw.index[i - 1].month])
    trend_eq, trend_trades = backtest(closes, tw)
    hold_eq, hold_trades = backtest(closes, hold_t, band=10.0, rebalance_days=first_of_month)
    out = {"start": tw.index[0].date().isoformat(), "end": tw.index[-1].date().isoformat(),
           "trades": {"trend": trend_trades, "hold": hold_trades}, "periods": {}, "equity": {"trend": trend_eq, "hold": hold_eq}}
    ts = pd.Timestamp(cut)
    for name, sl in (("older", slice(None, ts)), ("recent", slice(ts, None)), ("all", slice(None, None))):
        out["periods"][name] = {k: perf_stats(eq.loc[sl]) for k, eq in (("trend", trend_eq), ("hold", hold_eq))}
    return out


def adopt(res: dict) -> bool:
    for p in ("older", "recent"):
        t, h = res["periods"][p]["trend"], res["periods"][p]["hold"]
        if None in (t["sharpe"], h["sharpe"], t["cagr"]) or not (t["sharpe"] > h["sharpe"]
                                                                  and t["max_drawdown"] > h["max_drawdown"]
                                                                  and t["cagr"] > 0):
            return False
    return True


def render(res: dict, adopted: bool) -> str:
    lines = [f"# Crypto core trend lab ({res['start']} → {res['end']})", "",
             f"Adopted: **{adopted}** · trades: trend {res['trades']['trend']}, buy-and-hold {res['trades']['hold']}", "",
             "| Period | Strategy | CAGR | Sharpe | Max drawdown |", "|---|---|---:|---:|---:|"]
    for p in ("older", "recent", "all"):
        for k, lbl in (("trend", "Core trend"), ("hold", "Buy & hold 50/50")):
            s = res["periods"][p][k]
            lines.append(f"| {p} | {lbl} | {s['cagr'] * 100:+.1f}% | {s['sharpe']:.2f} | {s['max_drawdown'] * 100:.1f}% |")
    return "\n".join(lines)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--bars", required=True)
    ap.add_argument("--out", default=None)
    a = ap.parse_args()
    store = BarStore(Path(a.bars))
    closes = {c: clean(store.load("crypto", c))["close"] for c in COINS}
    res = run(closes, cutoff_for(date.today(), get_param("validation.recent_years")))
    text = render(res, adopt(res))
    print(text)
    if a.out:
        Path(a.out).write_text(text + "\n", encoding="utf-8")
        eq = pd.DataFrame(res["equity"])
        eq.to_csv(Path(a.out).with_suffix(".csv"))


if __name__ == "__main__":
    main()
