"""Round 10: the Core book, unchanged, on the years before its ETFs existed, next to plain portfolios.

Usage: uv run python scripts/corebook_history_lab.py   (downloads everything from Yahoo)
"""
from __future__ import annotations

import sys
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.engine.corebook.book import BILLS, align, targets  # noqa: E402
from app.engine.corebook.simulate import simulate  # noqa: E402
from app.engine.corebook.sleeves import COINS, TREND_ASSETS  # noqa: E402
from app.providers.stocks import fetch_yahoo_chart  # noqa: E402

# market -> [(fund, used from)]; a later fund takes over by its returns
STAND_INS = {"SPY": [("VFINX", "1986-01-01")], "EFA": [("VWIGX", "1988-01-01"), ("VGTSX", "1996-05-01")], "EEM": [("VEIEX", "1994-05-04")],
             "TLT": [("VUSTX", "1986-05-19")], "IEF": [("VFITX", "1991-10-28")], "VNQ": [("FRESX", "1986-11-14"), ("VGSIX", "1996-06-01")],
             "GLD": [("GC=F", "2000-08-30")], "DBC": [("^SPGSCI", "1986-01-01")]}
END, SPLIT = "2007-05-31", "1997-12-31"


def chained(parts: list[tuple[str, str]]) -> pd.Series:
    out = None
    for fund, start in parts:
        c = fetch_yahoo_chart(fund, date(1985, 1, 1))["close"][start:]
        out = c if out is None else pd.concat([out[:c.index[0]], c.iloc[1:] * out.asof(c.index[0]) / c.iloc[0]])
    return out


def old_prices() -> tuple[pd.DataFrame, pd.Series]:
    px = align({s: chained(p) for s, p in STAND_INS.items()})[:END]
    rate = fetch_yahoo_chart("^IRX", date(1985, 1, 1))["close"]
    rate = rate[rate < 20].reindex(px.index).ffill().shift(1) / 100 / 252
    return px, rate.fillna(0.0)


def new_prices() -> tuple[pd.DataFrame, pd.Series]:
    px = align({s: fetch_yahoo_chart(s, date(2004, 1, 1))["close"] for s in (*TREND_ASSETS, BILLS) if s not in COINS})
    return px, px[BILLS].pct_change(fill_method=None).fillna(0.0)


def balanced(px: pd.DataFrame, bonds: pd.DataFrame, side: float) -> pd.Series:
    """60% stocks, 40% bonds, set back on the first trading day of each year."""
    r = pd.DataFrame({"s": px["SPY"].pct_change(fill_method=None), "b": bonds}).fillna(0.0)
    w, value, out, year = np.array([0.6, 0.4]), 1.0, [], None
    for day, x in zip(r.index, r.to_numpy(), strict=True):
        g = 1 + float(w @ x)
        value, w = value * g, w * (1 + x) / g
        if day.year != year:
            value *= 1 - float(np.abs(w - [0.6, 0.4]).sum()) * side
            w, year = np.array([0.6, 0.4]), day.year
        out.append(value)
    return pd.Series(out, r.index)


def bond_returns(px: pd.DataFrame) -> pd.Series:
    medium = px["IEF"].pct_change(fill_method=None)
    ready = px["IEF"].shift(252).notna()
    return medium.where(ready, px["TLT"].pct_change(fill_method=None))


def stats(eq: pd.Series, bills: pd.Series, a: str | None, b: str | None) -> dict:
    r = eq.pct_change().loc[a:b].dropna()
    ex, curve = r - bills.reindex(r.index), (1 + r).cumprod()
    return {"a_year": curve.iloc[-1] ** (252 / len(r)) - 1, "sharpe": ex.mean() / ex.std() * 252 ** 0.5,
            "worst": (curve / curve.cummax().clip(lower=1.0) - 1).min(), "t": ex.mean() / ex.std() * len(ex) ** 0.5}


def table(title: str, px: pd.DataFrame, bills: pd.Series, start: str, periods: list[tuple[str | None, str | None]]) -> None:
    print(f"\n{title}")
    want = targets(px)[start:]
    for side in (0.0005, 0.0010):
        book = simulate(px[start:], want, dict.fromkeys(want, side), bills[start:])
        lines = {"Core book": book.equity, "60/40": balanced(px[start:], bond_returns(px)[start:], side), "Stocks": px["SPY"][start:]}
        for name, eq in lines.items():
            cells = [f"{s['a_year']:+6.1%} {s['sharpe']:5.2f} {s['worst']:6.1%} t{s['t']:5.1f}" for a, b in periods if (s := stats(eq, bills, a, b))]
            print(f"  {side:.2%} {name:10}", " | ".join(cells))


def main() -> None:
    px, bills = old_prices()
    start = str(max(px[s].dropna().index[252] for s in ("SPY", "TLT")).date())
    print("a year, Sharpe above T-bills, worst drop, t; starts", start)
    table("Never seen: all | to 1997 | 1998 on", px, bills, start, [(None, None), (None, SPLIT), ("1998-01-01", None)])
    new, new_bills = new_prices()
    table("Known years (no coins): 2007-06 on | to 2017 | 2018 on", new, new_bills, "2007-06-01", [(None, None), (None, "2017-12-31"), ("2018-01-01", None)])
    # one line over both halves: the longest view there is
    joined = []
    for p, b, first in ((px, bills, start), (new, new_bills, "2007-06-01")):
        w = targets(p)[first:]
        parts = {"Core book": simulate(p[first:], w, dict.fromkeys(w, 0.0005), b[first:]).equity, "60/40": balanced(p[first:], bond_returns(p)[first:], 0.0005),
                 "Stocks": p["SPY"][first:]}
        joined.append(({k: v.pct_change().dropna() for k, v in parts.items()}, b))
    print("\nBoth together")
    both = pd.concat([b for _, b in joined]).groupby(level=0).first()
    for name in joined[0][0]:
        r = pd.concat([j[name] for j, _ in joined])
        eq = pd.concat([pd.Series([1.0], [r.index[0] - pd.Timedelta(days=1)]), (1 + r).cumprod()])
        s = stats(eq, both, None, None)
        print(f"  {name:10} {s['a_year']:+.1%} Sharpe {s['sharpe']:.2f} worst {s['worst']:.1%} t {s['t']:.1f} years {len(r) / 252:.0f}")


if __name__ == "__main__":
    main()
