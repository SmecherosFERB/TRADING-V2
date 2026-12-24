"""Round 20: bonds only when they pay more than T-bills (K1), stocks halved only in a slowdown (K2); trading at the open (O1) or late (O2).

Usage: uv run python scripts/corebook_macro_lab.py   (downloads everything from Yahoo and FRED)
"""
from __future__ import annotations

import io
import sys
from contextlib import contextmanager
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.engine.corebook import sleeves  # noqa: E402
from app.engine.corebook.book import align, targets  # noqa: E402
from app.engine.corebook.indicators import trend_score, volatility  # noqa: E402
from app.engine.corebook.simulate import next_weights, simulate  # noqa: E402
from app.providers import http  # noqa: E402
from app.providers.macro import FRED_HEADERS  # noqa: E402
from app.providers.stocks import fetch_yahoo_chart  # noqa: E402
from scripts.corebook_history_lab import new_prices, old_prices, stats  # noqa: E402

START = "1987-05-18"
BONDS = ["TLT", "IEF"]
FRED = "https://fred.stlouisfed.org/graph/fredgraph.csv"


def bonds_pay(index: pd.DatetimeIndex) -> pd.Series:
    """True on days when the 10-year yield closed above the 13-week rate."""
    ten, bill = (fetch_yahoo_chart(s, date(1985, 1, 1))["close"] for s in ("^TNX", "^IRX"))
    gap = (ten - bill[bill < 20]).dropna()
    return (gap > 0).reindex(index.union(gap.index)).ffill().reindex(index).fillna(True).astype(bool)


def slowdown(index: pd.DatetimeIndex) -> pd.Series:
    """True from the 10th of the month after one in which unemployment stood above its 12-month average."""
    df = pd.read_csv(io.StringIO(http.get(FRED, params={"id": "UNRATE"}, headers=FRED_HEADERS).text), parse_dates=["observation_date"], na_values=".")
    rate = df.set_index("observation_date")["UNRATE"].dropna()
    worse = rate > rate.rolling(12).mean()
    worse.index = worse.index + pd.DateOffset(months=1, days=9)
    return worse.astype(float).reindex(index.union(worse.index)).ffill().reindex(index) == 1


@contextmanager
def rules(pay: pd.Series | None = None, slow: pd.Series | None = None):
    score, equity = sleeves.trend_score, sleeves.SLEEVES["equity"]

    def score_with(px: pd.DataFrame, lookbacks: tuple[int, ...]) -> pd.DataFrame:
        s = trend_score(px, lookbacks).copy()
        held = [c for c in BONDS if c in s]
        s[held] = s[held].where(pay.reindex(s.index), 0.0)
        return s

    def equity_with(closes: pd.DataFrame, target_vol: float = 0.15, vol_days: int = 21, sma_days: int = 200) -> pd.DataFrame:
        px = closes[["SPY"]]
        w = (target_vol / volatility(px, vol_days)).clip(upper=1.0)
        sma = px.rolling(sma_days).mean()
        half = (px <= sma) & pd.DataFrame({"SPY": slow.reindex(px.index)})
        return sleeves._weekly(w.where(~half, w / 2).where(sma.notna(), 0.0).fillna(0.0))
    try:
        if pay is not None:
            sleeves.trend_score = score_with
        if slow is not None:
            sleeves.SLEEVES["equity"] = equity_with
        yield
    finally:
        sleeves.trend_score, sleeves.SLEEVES["equity"] = score, equity


def book(px: pd.DataFrame, bills: pd.Series, start: str, side: float) -> pd.Series:
    w = targets(px)[start:]
    return simulate(px[start:], w, dict.fromkeys(w, side), bills[start:]).equity


def at_the_open(px: pd.DataFrame, opens: pd.DataFrame, bills: pd.Series, start: str, side: float) -> pd.Series:
    """As `simulate`, but the trade after a check happens at that next day's open."""
    want = targets(px)[start:]
    cols = list(want)
    night = (opens[cols] / px[cols].shift(1) - 1)[start:].fillna(0.0).to_numpy()
    day = (px[cols] / opens[cols] - 1)[start:].fillna(0.0).to_numpy()
    b = bills.reindex(want.index).fillna(0.0).to_numpy()
    check, target = want.index.isin(sleeves.week_ends(want.index)), want.to_numpy()
    w, value, out = np.zeros(len(cols)), 1.0, []
    for i in range(len(want)):
        g = 1 + float(w @ night[i]) + (1 - w.sum()) * b[i]
        value, w = value * g, w * (1 + night[i]) / g
        if i and check[i - 1]:
            new = next_weights(w, target[i - 1])
            value, w = value * (1 - float(np.abs(new - w).sum()) * side), new
        g = 1 + float(w @ day[i])
        value, w = value * g, w * (1 + day[i]) / g
        out.append(value)
    return pd.Series(out, want.index)


def show(s: dict) -> str:
    return f"{s['a_year']:+.1%} {s['sharpe']:.3f} {s['worst']:.1%}"


def main() -> None:
    old, old_bills = old_prices()
    new, new_bills = new_prices()
    periods = [("1987-2007", old, old_bills, START, None, None), ("2007-2017", new, new_bills, "2007-06-01", None, "2017-12-31"),
               ("2018-2026", new, new_bills, "2018-01-01", None, None)]
    pay = pd.concat([bonds_pay(old.index), bonds_pay(new.index)]).groupby(level=0).first()
    slow = pd.concat([slowdown(old.index), slowdown(new.index)]).groupby(level=0).first()
    print("days bonds pay less:", (~pay[START:]).groupby(pay[START:].index.year).mean().loc[lambda s: s > 0].round(2).to_dict())
    print("days in a slowdown:", slow[START:].groupby(slow[START:].index.year).mean().loc[lambda s: s > 0].round(2).to_dict())
    versions = {"today": {}, "K1": {"pay": pay}, "K2": {"slow": slow}}
    print("\na year, Sharpe above T-bills, worst drop")
    for side in (0.0005, 0.0010):
        for name, kw in versions.items():
            with rules(**kw):
                line = [show(stats(book(px, bills, start, side), bills, a, b)) for _, px, bills, start, a, b in periods]
                both = pd.concat([book(old, old_bills, START, side).pct_change().dropna(), book(new, new_bills, "2007-06-01", side).pct_change().dropna()])
            eq = pd.concat([pd.Series([1.0], [both.index[0] - pd.Timedelta(days=1)]), (1 + both).cumprod()])
            line.append(show(stats(eq, pd.concat([old_bills, new_bills]).groupby(level=0).first(), None, None)))
            print(f"  {side:.2%} {name:6} " + " | ".join(line))

    # O1 and O2, today's book
    raw = {s: fetch_yahoo_chart(s, date(2004, 1, 1)) for s in new if s != "BIL"}
    opens = align({"SPY": raw["SPY"]["open"], **{s: d["open"] for s, d in raw.items()}}).reindex(new.index)
    a = "2007-06-01"
    print("\nO1, next close / next open:")
    for name, lo, hi in (("2007-2026", None, None), ("2007-2017", None, "2017-12-31"), ("2018-2026", "2018-01-01", None)):
        print(f"  {name}: {show(stats(book(new, new_bills, a, 0.0005), new_bills, lo, hi))} | {show(stats(at_the_open(new, opens, new_bills, a, 0.0005), new_bills, lo, hi))}")
    print("O2, days late:")
    want, px = targets(new)[a:], new[a:]
    ends = px.index.isin(sleeves.week_ends(px.index))
    for late in (0, 1, 2, 5, 10):
        checks = px.index[pd.Series(ends).shift(late, fill_value=False).to_numpy()]
        eq = simulate(px, want.shift(late).fillna(0.0), dict.fromkeys(want, 0.0005), new_bills[a:], checks=checks).equity
        print(f"  {late:2}: {show(stats(eq, new_bills, None, None))} | since 2018 {show(stats(eq, new_bills, '2018-01-01', None))}")


if __name__ == "__main__":
    main()
