"""Round 12: the Core book's trend part on more markets (W1), and decided on every day of the week (T1).

Usage: uv run python scripts/corebook_wider_lab.py   (downloads everything from Yahoo)
"""
from __future__ import annotations

import sys
from contextlib import contextmanager
from datetime import date
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.engine.corebook import sleeves  # noqa: E402
from app.engine.corebook.book import align, targets  # noqa: E402
from app.engine.corebook.simulate import simulate  # noqa: E402
from app.providers.stocks import fetch_yahoo_chart  # noqa: E402
from scripts.corebook_history_lab import END, STAND_INS, chained, new_prices, old_prices, stats  # noqa: E402

OLD_MORE = {"LQD": "VWESX", "HYG": "VWEHX", "TIP": "VIPSX", "VGK": "VEURX", "EWJ": "VPACX"}
MORE = ("LQD", "HYG", "TIP", "VGK", "EWJ", "SLV", "DBA", "DBB", "UUP", "FXY")
START = "1987-05-18"


@contextmanager
def changed(**values):
    """The sleeves with other constants, for this block only."""
    before = {k: getattr(sleeves, k) for k in values}
    try:
        for k, v in values.items():
            setattr(sleeves, k, v)
        yield
    finally:
        for k, v in before.items():
            setattr(sleeves, k, v)


def decided_on(weekday: int):
    """Each week's last trading day up to `weekday` (0 = Monday)."""
    def ends(index: pd.DatetimeIndex) -> pd.DatetimeIndex:
        s = pd.Series(index, index=index)[index.day_of_week <= weekday]
        return pd.DatetimeIndex(s.groupby(s.index.to_period("W-SUN")).max())
    return ends


def returns(px: pd.DataFrame, bills: pd.Series, start: str, side: float) -> pd.Series:
    w = targets(px)[start:]
    return simulate(px[start:], w, dict.fromkeys(w, side), bills[start:]).equity


def main() -> None:
    old, old_bills = old_prices()
    new, new_bills = new_prices()
    old_all = align({**{s: chained(p) for s, p in STAND_INS.items()}, **{s: fetch_yahoo_chart(f, date(1985, 1, 1))["close"] for s, f in OLD_MORE.items()}})[:END]
    new_all = align({**{s: new[s].dropna() for s in new}, **{s: fetch_yahoo_chart(s, date(2004, 1, 1))["close"] for s in MORE}})
    for name, px in (("old", old_all[list(OLD_MORE)]), ("new", new_all[list(MORE)])):          # is the data sound?
        r = px.pct_change(fill_method=None)
        print(name, {s: (str(px[s].first_valid_index().date()), f"{r[s].abs().max():.1%}") for s in px})
    periods = [("1987–2007", old, old_all, old_bills, START, None), ("2007–2017", new, new_all, new_bills, "2007-06-01", "2017-12-31"),
               ("2018–2026", new, new_all, new_bills, "2018-01-01", None)]
    print("\nW1: a year, Sharpe above T-bills, worst drop")
    for side in (0.0005, 0.0010):
        for name, px, wide, bills, a, b in periods:
            line = []
            for table, assets in ((px, sleeves.TREND_ASSETS), (wide, (*sleeves.TREND_ASSETS, *MORE))):
                with changed(TREND_ASSETS=assets):
                    s = stats(returns(table, bills, a, side), bills, a, b)
                line.append(f"{s['a_year']:+.1%} {s['sharpe']:.3f} {s['worst']:.1%}")
            print(f"  {side:.2%} {name}: today {line[0]} | wider {line[1]}")
    print("\nT1: decided on")
    for d, name in enumerate(("Monday", "Tuesday", "Wednesday", "Thursday", "Friday")):
        with changed(week_ends=decided_on(d)):
            parts = [returns(old, old_bills, START, 0.0005).pct_change().dropna(), returns(new, new_bills, "2007-06-01", 0.0005).pct_change().dropna()]
        r = pd.concat(parts)
        eq = pd.concat([pd.Series([1.0], [r.index[0] - pd.Timedelta(days=1)]), (1 + r).cumprod()])
        s = stats(eq, pd.concat([old_bills, new_bills]).groupby(level=0).first(), None, None)
        print(f"  {name:10} {s['a_year']:+.1%} {s['sharpe']:.3f} {s['worst']:.1%}")


if __name__ == "__main__":
    main()
