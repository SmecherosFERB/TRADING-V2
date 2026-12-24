"""Round 15, known dates: Treasury auctions (T1), the day before the Fed speaks (F2), only the nights (N1).

Usage: uv run python scripts/dates_lab.py --prices DIR --vix DIR --minutes DIR --events DIR
--events holds auctions.csv (fiscaldata.treasury.gov, auctions_query) and fomc.csv (one column `date`: the last day of each scheduled meeting).
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts import intraday_lab  # noqa: E402
from scripts.edge_stats import line, parts, rule1, stats  # noqa: E402
from scripts.flow_lab import BORROW, World  # noqa: E402

PAPER_END = {"T1": "2013-09-01", "F2": "2011-04-01", "N1": "2015-01-01"}


def auction_days(events: Path, term: str = "10-Year") -> pd.DatetimeIndex:
    d = pd.read_csv(events / "auctions.csv", parse_dates=["auction_date"])
    return pd.DatetimeIndex(sorted(set(d.loc[d["original_security_term"] == term, "auction_date"])))


def around(index: pd.DatetimeIndex, events: pd.DatetimeIndex, before: int, after: int) -> pd.Series:
    """Position held during each day: −1 on the `before` days up to and including the event, +1 on the `after` days that follow."""
    pos = np.zeros(len(index))
    for e in events[(events >= index[0]) & (events <= index[-1])]:
        i = index.searchsorted(e)
        pos[max(0, i - before + 1):i + 1] -= 1
        pos[i + 1:i + 1 + after] += 1
    return pd.Series(np.clip(pos, -1, 1), index)


def t1(w: World, events: Path, times: float = 1, before: int = 5, after: int = 5, bond: str = "IEF", term: str = "10-Year") -> pd.Series:
    r = w.ret(bond).dropna()
    held = around(r.index, auction_days(events, term), before, after)
    turn = held.diff().abs().fillna(held.abs())
    return w.bills.reindex(r.index) + held * r - turn * 0.0001 * times - (held < 0) * BORROW / 252


def fed_days(events: Path) -> pd.DatetimeIndex:
    return pd.DatetimeIndex(pd.read_csv(events / "fomc.csv", parse_dates=["date"])["date"])


def f2(w: World, events: Path, bars: pd.DataFrame, times: float = 1, start: int = 14 * 60, end: int = 13 * 60 + 55) -> pd.Series:
    """The whole gain is booked on the day of the decision."""
    g = intraday_lab.grids(bars)
    days, close = g["days"], g["close"]
    fed = days.isin(fed_days(events))
    buy, sell = close[:, start - intraday_lab.OPEN - 1], close[:, end - intraday_lab.OPEN - 1]
    out = w.bills.reindex(days).fillna(0.0)
    for i in np.flatnonzero(fed):
        if i:
            out.iloc[i] += sell[i] / buy[i - 1] - 1 - 0.0002 * times
    return out


def n1(w: World, times: float = 1, symbol: str = "SPY") -> pd.Series:
    px = w.px[symbol].reindex(w.index)
    return (px["open"] / px["close"].shift(1) - 1 - 0.0001 * times).dropna()


def judge(name: str, code: str, run, w: World) -> None:
    x1, x2 = run(1), run(2)
    p1, p2 = (parts(x, w.bills, 252) for x in (x1, x2))
    after = stats(x1[x1.index >= PAPER_END[code]], w.bills, 252)
    checks = {**rule1(p1, p2), "after the paper ≥ .5": after["sharpe"] >= 0.5}
    print("\n" + line(name, p1) + "\n" + line("  costs ×2", p2))
    print(f"  after the paper: Sharpe {after['sharpe']:.2f}, {after['cagr']:+.1%} a year | {'PASS' if all(checks.values()) else 'fail: ' + ', '.join(k for k, v in checks.items() if not v)}")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    for x in ("prices", "vix", "minutes", "events"):
        ap.add_argument(f"--{x}", type=Path, required=True)
    a = ap.parse_args()
    w = World(a.prices, a.vix)
    bars = intraday_lab.load(a.minutes, "SPY")
    judge("T1 auctions, IEF", "T1", lambda k: t1(w, a.events, k), w)
    judge("F2 before the Fed, SPY", "F2", lambda k: f2(w, a.events, bars, k), w)
    judge("N1 only nights, SPY", "N1", lambda k: n1(w, k), w)

    print("\nreported, not judged")
    r = w.ret("IEF").dropna()
    held = around(r.index, auction_days(a.events), 5, 5)
    for x, y in ((None, "2013-08-31"), ("2013-09-01", None)):
        h, q = held[x:y], r[x:y]
        print(f"  IEF a day, {x or 'start'} to {y or 'end'}: before auctions {q[h < 0].mean() * 1e4:+.1f} bp, after {q[h > 0].mean() * 1e4:+.1f} bp, other days {q[h == 0].mean() * 1e4:+.1f} bp")
    spy, fed = w.ret("SPY"), w.index.isin(fed_days(a.events))
    for x, y in (("1994", "2011-03-31"), ("2011-04-01", "2023-12-22"), ("2023-12-23", None)):
        s, f = spy[x:y], pd.Series(fed, w.index)[x:y]
        d = s[f]
        print(f"  SPY close to close on Fed days, {x} to {y or 'end'}: {d.mean() * 1e4:+.0f} bp (t {d.mean() / d.std() * len(d) ** .5:.1f}, {len(d)} days), other days {s[~f].mean() * 1e4:+.1f} bp")


if __name__ == "__main__":
    main()
