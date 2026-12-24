"""Rounds 14 and 18: half the Core book, half simply the market (A1, A2); the shares of its two parts swapped (X1). Usage: uv run python scripts/corebook_mix_lab.py --etfs DIR --crypto DIR"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.engine import portfolios as pf  # noqa: E402
from app.engine.corebook.book import BILLS, align, targets  # noqa: E402
from app.engine.corebook.simulate import simulate  # noqa: E402
from app.engine.corebook.sleeves import COINS, TREND_ASSETS  # noqa: E402
from app.engine.costs import cost_of  # noqa: E402
from app.store import BarStore  # noqa: E402
from scripts.account_lab import BAND, load  # noqa: E402
from scripts.corebook_history_lab import new_prices, old_prices, stats  # noqa: E402
from scripts.corebook_wider_lab import START  # noqa: E402

MIXES = {"today": None, "A1 half 60/40": {"SPY": 0.6, "IEF": 0.4}, "A2 half SPY": {"SPY": 1.0}, "X1 less trend": "swapped"}
RECENT = "2023-12-23"


def mixed(px: pd.DataFrame, hold: dict[str, float] | str | None) -> pd.DataFrame:
    if hold == "swapped":
        return targets(px, {"trend": 0.375, "equity": 0.625})
    w = targets(px)
    if hold is None:
        return w
    plain = pd.DataFrame(0.0, w.index, w.columns)
    for s, x in hold.items():
        there = px[s].notna()
        plain.loc[there, s] += x
        if s == "IEF":
            plain.loc[~there, "TLT"] += x
    return 0.5 * w + 0.5 * plain


def show(s: dict) -> str:
    return f"{s['a_year']:+.1%} {s['sharpe']:.2f} {s['worst']:.1%}"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--etfs", type=Path, required=True)
    ap.add_argument("--crypto", type=Path, required=True)
    a = ap.parse_args()
    (old, ob), (new, nb) = old_prices(), new_prices()
    periods = {"1987–2007": (old, ob, START, None), "2007–2017": (new, nb, "2007-06-01", "2017-12-31"), "2018–2026": (new, nb, "2018-01-01", None)}
    for side in (0.0005, 0.001):
        print(f"\n{side:.2%} a side: a year, Sharpe above T-bills, worst drop — {' | '.join(periods)}")
        for name, hold in MIXES.items():
            cells = [show(stats(simulate(px[x:y], mixed(px, hold)[x:y], dict.fromkeys(px.columns, side), b[x:y]).equity, b, None, None))
                     for px, b, x, y in periods.values()]
            print(f"  {name:14}", " | ".join(cells))
        print(f"  {'SPY':14}", " | ".join(show(stats(px["SPY"][x:y], b, None, None)) for px, b, x, y in periods.values()))

    funds = load(BarStore(a.etfs), "stocks", [s for s in (*TREND_ASSETS, BILLS) if s not in COINS])
    coins = load(BarStore(a.crypto), "crypto", COINS)
    px = align({**funds, **coins})
    bills = px[BILLS].pct_change(fill_method=None).fillna(0.0)
    days = [d for d in pf.rebalance_days(coins["BTC"].index, "weekly") if d >= coins["BTC"].index[0] + pd.Timedelta(days=35)]
    for k in (1, 2):
        trend, _ = pf.run_schedule(coins, pf.crypto_trend_schedule(coins, days, 28), k * cost_of("crypto"), band=BAND())
        trend = trend.reindex(px.index).pct_change(fill_method=None).fillna(0.0)
        print(f"\nwhole account, 2017-12-29 on, costs ×{k} — older | recent | all")
        for name, hold in {**MIXES, "SPY": {}}.items():
            if name == "SPY":
                eq = px["SPY"]
            else:
                w = mixed(px, hold)
                book = simulate(px, w, {s: k * cost_of("crypto" if s in COINS else "stocks") for s in w}, bills).equity.pct_change()
                parts = pd.DataFrame({"book": book, "trend": trend}).fillna(0.0)["2017-12-29":"2026-11-30"]
                month = parts.index.to_period("M")
                grown = (1 + parts).groupby(month).cumprod()                   # set back to 90/10 each month
                value = grown["book"] * 0.9 + grown["trend"] * 0.1
                last = value.groupby(month).last().shift(1).fillna(1.0).cumprod()
                eq = value * last.reindex(month).to_numpy()
            eq = eq["2017-12-29":"2026-11-30"]
            print(f"  {name:14}", " | ".join(show(stats(eq, bills, x, y)) for x, y in ((None, RECENT), (RECENT, None), (None, None))))


if __name__ == "__main__":
    main()
