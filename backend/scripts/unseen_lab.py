"""Round 7: I2 and the bundle in the months after the minute archive ends (rules in the spec), from half-hour bars.

Usage:  uv run python scripts/unseen_lab.py --bars DIR --half CSV --prices DIR --vix DIR --archive DIR
CSV: datetime;open;high;low;close;volume in New York time, regular session.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from scripts import crypto_lab, flow_lab, intraday_lab  # noqa: E402
from scripts.bundle_lab import MOVE, bundle  # noqa: E402

UNSEEN = pd.Timestamp("2026-04-01")


def half_hours(bars: pd.DataFrame) -> pd.DataFrame:
    how = {"open": "first", "high": "max", "low": "min", "close": "last", "volume": "sum"}
    return bars.resample("30min").agg(how).dropna(subset=["open"])


def summary(name: str, r: pd.Series, bills: pd.Series) -> str:
    ex, v = r - bills.reindex(r.index).fillna(0.0), (1 + r).cumprod()
    drop = (v / v.cummax().clip(lower=1.0) - 1).min()
    return (f"{name:<22} {len(r)} days  return {v.iloc[-1] - 1:+.1%}  Sharpe above T-bills {ex.mean() / ex.std() * 252 ** 0.5:.2f}"
            f"  worst drop {drop:.1%}")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    for x in ("bars", "half", "prices", "vix", "archive"):
        ap.add_argument(f"--{x}", type=Path, required=True)
    a = ap.parse_args()
    minute = intraday_lab.load(a.bars, "QQQ")["2018":]
    exact, quick = (intraday_lab.backtest(b, 1.0, intraday_lab.COST)["ret"] for b in (minute, half_hours(minute)))
    same = np.corrcoef(exact, quick.reindex(exact.index).fillna(0.0))[0, 1]
    ann = [r.mean() / r.std() * 252 ** 0.5 for r in (exact, quick)]
    print(f"shortcut against minutes, 2018 → 2026-03: correlation {same:.3f}, Sharpe {ann[0]:.2f} exact, {ann[1]:.2f} shortcut")
    if same < 0.95:
        print("The shortcut isn't good enough: the unseen months are not reported.")
        return
    half = pd.read_csv(a.half, sep=";", index_col="datetime", parse_dates=True).sort_index().tz_localize("America/New_York")
    fresh = {k: intraday_lab.backtest(half, 1.0, intraday_lab.COST * k)["ret"] for k in (1, 2)}
    both = exact.index.intersection(fresh[1].index)
    print(f"both sources, {both[0].date()} → {both[-1].date()}: correlation {np.corrcoef(exact[both], fresh[1][both])[0, 1]:.3f} on {len(both)} days")
    fw = flow_lab.World(a.prices, a.vix)
    closes, volume = crypto_lab.load(a.archive)
    print("coins end", closes.index[-1].date(), "| bars end", half.index[-1])
    for k in (1, 2):
        i2 = pd.concat([intraday_lab.backtest(minute, 1.0, intraday_lab.COST * k)["ret"], fresh[k][fresh[k].index >= UNSEEN]])
        days = fw.index[(fw.index >= i2.index[0]) & (fw.index <= min(i2.index[-1], closes.index[-1]))]
        bills = fw.bills.reindex(days)
        c2 = crypto_lab.ensemble(closes, volume, fw.bills, 2, ["BTC", "ETH"], crypto_lab.COST * k)["equity"].reindex(days).pct_change(fill_method=None)
        members = pd.DataFrame({"C2": c2, "I2": i2.reindex(days) + bills, "M1": flow_lab.m1(fw, k).reindex(days), "V1": flow_lab.v1(fw, k).reindex(days)})
        ret, held = bundle(members, MOVE * k)
        print(f"\nunseen months, costs ×{k}")
        for n, r in {"I2": members["I2"], "bundle": ret, "  C2 (seen)": members["C2"], "  M1 (seen)": members["M1"], "  V1 (seen)": members["V1"],
                     "SPY": fw.ret("SPY").reindex(days)}.items():
            print(summary(n, r[UNSEEN:].fillna(0.0), bills))
        alone = i2[UNSEEN:] + fw.bills.reindex(i2[UNSEEN:].index).fillna(0.0)
        print(summary(f"I2 to {alone.index[-1].date()}", alone, fw.bills))
        if k == 1:
            print("shares now", held.iloc[-1].round(3).to_dict())
            print("months, bundle:", {str(p): f"{x:+.1%}" for p, x in ((1 + ret[UNSEEN:]).groupby(ret[UNSEEN:].index.to_period("M")).prod() - 1).items()})
            print("months, I2:    ", {str(p): f"{x:+.1%}" for p, x in ((1 + members['I2'][UNSEEN:]).groupby(members[UNSEEN:].index.to_period("M")).prod() - 1).items()})


if __name__ == "__main__":
    main()
