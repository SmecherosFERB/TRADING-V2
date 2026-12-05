"""Core trend lab: trend-with-cash vs buy-and-hold, older years vs the last 3 (crypto BTC/ETH or stocks SPY/QQQ).

Usage:  uv run python scripts/core_trend_lab.py --bars ../data/bars [--market crypto|stocks] [--out report.md]
Rules fixed in docs/superpowers/specs/2026-12-04-crypto-core-trend-design.md and
2026-12-05-stock-core-trend-design.md: adopted only if, in BOTH periods, the trend has a higher Sharpe, a smaller
maximum drawdown and a positive CAGR. Stocks: votes against T-bills (BIL), cash earns BIL's return.
"""
from __future__ import annotations

import argparse
import sys
from datetime import date
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.config import get_param  # noqa: E402
from app.engine.core_trend import CONFIG, backtest, perf_stats, target_weights  # noqa: E402
from app.engine.setups.base import clean  # noqa: E402
from app.store import BarStore  # noqa: E402
from scripts.strategy_lab import cutoff_for  # noqa: E402

COINS = ("BTC", "ETH")


def run(closes: dict[str, pd.Series], cut: date, market: str = "crypto", cash: pd.Series | None = None) -> dict:
    cfg = CONFIG[market]
    tw = target_weights(closes, cfg["horizons"], cfg["vol_target"], cfg["vol_window"], hurdle=cash,
                        periods=cfg["periods"]).dropna()
    hold_t = pd.DataFrame({n: 1 / len(closes) for n in closes}, index=tw.index)
    first_of_month = pd.DatetimeIndex([d for i, d in enumerate(tw.index) if i == 0 or d.month != tw.index[i - 1].month])
    trend_eq, trend_trades = backtest(closes, tw, cost=cfg["cost"], band=cfg["band"], cash=cash)
    hold_eq, hold_trades = backtest(closes, hold_t, cost=cfg["cost"], band=10.0, rebalance_days=first_of_month)
    out = {"start": tw.index[0].date().isoformat(), "end": tw.index[-1].date().isoformat(),
           "trades": {"trend": trend_trades, "hold": hold_trades}, "periods": {}, "equity": {"trend": trend_eq, "hold": hold_eq}}
    ts = pd.Timestamp(cut)
    for name, sl in (("older", slice(None, ts)), ("recent", slice(ts, None)), ("all", slice(None, None))):
        out["periods"][name] = {k: perf_stats(eq.loc[sl], cfg["periods"]) for k, eq in (("trend", trend_eq), ("hold", hold_eq))}
    return out


def adopt(res: dict) -> bool:
    for p in ("older", "recent"):
        t, h = res["periods"][p]["trend"], res["periods"][p]["hold"]
        if None in (t["sharpe"], h["sharpe"], t["cagr"]) or not (t["sharpe"] > h["sharpe"]
                                                                  and t["max_drawdown"] > h["max_drawdown"]
                                                                  and t["cagr"] > 0):
            return False
    return True


def render(res: dict, adopted: bool, market: str = "crypto") -> str:
    assets = "/".join(CONFIG[market]["assets"])
    lines = [f"# {market.capitalize()} core trend lab, {assets} ({res['start']} → {res['end']})", "",
             f"Adopted: **{adopted}** · trades: trend {res['trades']['trend']}, buy-and-hold {res['trades']['hold']}", "",
             "| Period | Strategy | CAGR | Sharpe | Max drawdown |", "|---|---|---:|---:|---:|"]
    for p in ("older", "recent", "all"):
        for k, lbl in (("trend", "Core trend"), ("hold", f"Buy & hold 50/50 {assets}")):
            s = res["periods"][p][k]
            lines.append(f"| {p} | {lbl} | {s['cagr'] * 100:+.1f}% | {s['sharpe']:.2f} | {s['max_drawdown'] * 100:.1f}% |")
    return "\n".join(lines)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--bars", required=True)
    ap.add_argument("--market", default="crypto", choices=["crypto", "stocks"])
    ap.add_argument("--out", default=None)
    a = ap.parse_args()
    store = BarStore(Path(a.bars))
    cfg = CONFIG[a.market]
    closes = {c: clean(store.load(a.market, c))["close"] for c in cfg["assets"]}
    cash = clean(store.load(a.market, cfg["hurdle"]))["close"] if cfg["hurdle"] else None
    if cash is not None:  # start once every series has data
        first = max(s.index[0] for s in [*closes.values(), cash])
        closes = {k: v[v.index >= first] for k, v in closes.items()}
        cash = cash[cash.index >= first]
    res = run(closes, cutoff_for(date.today(), get_param("validation.recent_years")), a.market, cash)
    text = render(res, adopt(res), a.market)
    print(text)
    if a.out:
        Path(a.out).write_text(text + "\n", encoding="utf-8")
        eq = pd.DataFrame(res["equity"])
        eq.to_csv(Path(a.out).with_suffix(".csv"))


if __name__ == "__main__":
    main()
