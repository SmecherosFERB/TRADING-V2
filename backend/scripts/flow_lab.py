"""Round 5 of the new-edges program: trades that others are forced to make (rules in the spec, fixed first).

M1 front-runs balanced funds (Harvey, Mazzoleni & Melone, NBER 33554), V1 sells crash insurance while the VIX curve is
calm, U1 holds SPY only around the turn of the month.

Usage:  uv run python scripts/flow_lab.py --prices DIR --vix DIR [--minutes DIR] --json OUT
DIR of --prices holds SPY, QQQ, IEF, TLT, BIL, VIXY and IRX as parquet; --minutes the 1-minute files by month.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from scripts.edge_stats import line, parts, rule1, stats  # noqa: E402

BORROW = 0.003
PAPER_END = {"M1": "2023-03-18", "U1": "2009-01-01", "V1": "2019-01-01"}


def drift(stock: pd.Series, bond: pd.Series, delta: float | None, target: float = 0.6, end: pd.Series | None = None
          ) -> pd.Series:
    """How far a fund's stock share is from its target at each close, before it trades that close. `delta` rebalances
    when the drift reaches it (0 = every day); with None the fund rebalances on the days marked in `end`."""
    w, out = target, np.empty(len(stock))
    last = None if end is None else end.to_numpy(bool)
    for i, (s, b) in enumerate(zip(stock.to_numpy(float), bond.to_numpy(float), strict=True)):
        up = w * (1 + s)
        w = up / (up + (1 - w) * (1 + b))
        out[i] = w - target
        if (last[i] if delta is None else abs(out[i]) >= delta):
            w = target
    return pd.Series(out, stock.index)


def month_place(index: pd.DatetimeIndex) -> tuple[pd.Series, pd.Series]:
    """(trading days left in the month counting today: 1 = last; trading day of the month: 1 = first)."""
    s = pd.Series(1, index)
    month = index.to_period("M")
    return s[::-1].groupby(month[::-1]).cumsum()[::-1], s.groupby(month).cumsum()


def flow_position(stock: pd.Series, bond: pd.Series, days: int = 5, top: float = 0.025, target: float = 0.6) -> pd.Series:
    """The paper's position at each close: above zero = long stocks and short bonds, held until the next close."""
    left, first = month_place(stock.index)
    grid = [round(x * 0.001, 4) for x in range(int(round(top * 1000)) + 1)]
    threshold = sum(drift(stock, bond, d, target) for d in grid) / len(grid)
    calendar = drift(stock, bond, None, target, left == 1)
    ends = (-np.sign(calendar)).where(left <= days, 0.0)
    four = np.sign(calendar.where(left == 4)).ffill()               # four trading days before the month's end
    ends = ends.where(first != 1, four).fillna(0.0)
    return ((-threshold / 0.015 + ends) / 2).clip(-1, 1)


def long_short(pos: pd.Series, a: pd.Series, b: pd.Series, bills: pd.Series, cost: float) -> pd.Series:
    """`pos` decided and traded at a close earns the next day's a − b on top of T-bills."""
    held = pos.shift(1).fillna(0.0)
    turn = pos.diff().abs().fillna(0.0).shift(1).fillna(0.0)
    return bills + held * (a - b) - turn * 2 * cost - held.abs() * BORROW / 252


def switched(on: pd.Series, asset: pd.Series, bills: pd.Series, cost: float) -> pd.Series:
    held = on.astype(float).shift(1).fillna(0.0)
    return held * asset + (1 - held) * bills - held.diff().abs().fillna(0.0) * 2 * cost


def cboe(path: Path) -> pd.Series:
    d = pd.read_csv(path)
    return pd.Series(d["CLOSE"].to_numpy(float), pd.to_datetime(d["DATE"], format="%m/%d/%Y"))


class World:
    def __init__(self, prices: Path, vix: Path):
        self.px = {}
        for p in prices.glob("*.parquet"):
            d = pd.read_parquet(p)
            d.index = pd.DatetimeIndex(d.index).tz_localize(None).normalize()
            self.px[p.stem] = d
        spy = self.px["SPY"]["close"].dropna()
        self.index = spy.index
        bil = self.px["BIL"]["close"].reindex(self.index).pct_change(fill_method=None)
        gap = pd.Series(self.index, self.index).diff().dt.days.fillna(1)
        irx = self.px["IRX"]["close"].reindex(self.index).ffill() / 100 * gap / 365
        self.bills = bil.where(bil.notna(), irx.shift(1)).fillna(0.0)      # the 13-week rate before BIL existed
        near, far = cboe(vix / "VIX.csv").align(cboe(vix / "VIX3M.csv"), join="inner")
        self.vix, self.vix3m = near.reindex(self.index), far.reindex(self.index)

    def ret(self, symbol: str) -> pd.Series:
        return self.px[symbol]["close"].reindex(self.index).pct_change(fill_method=None)


def m1(w: World, times: float = 1, bond: str = "IEF", stock: str = "SPY", pos: pd.Series | None = None, **kw) -> pd.Series:
    a, b = w.ret(stock), w.ret(bond)
    ok = a.notna() & b.notna()
    a, b = a[ok], b[ok]
    pos = flow_position(a, b, **kw) if pos is None else pos.reindex(a.index).fillna(0.0)
    return long_short(pos, a, b, w.bills.reindex(a.index), 0.0001 * times)


def v1(w: World, times: float = 1, size: float = 0.5, ratio: float = 1.0, late: int = 0, top: float | None = None) -> pd.Series:
    r = w.ret("VIXY").dropna()
    calm = w.vix < ratio * w.vix3m
    if top:
        calm &= w.vix < top
    on = calm.reindex(r.index).ffill().fillna(False).astype(bool).shift(late).fillna(False).astype(bool)
    return switched(on, -size * r, w.bills.reindex(r.index), 0.0005 * times)


def u1(w: World, times: float = 1, before: int = 1, after: int = 3, symbol: str = "SPY") -> pd.Series:
    r = w.ret(symbol).dropna()
    left, first = month_place(r.index)
    inside = (left <= before) | (first <= after)
    on = inside.shift(-1).fillna(False).astype(bool)                       # in at the close before the first day inside
    return switched(on, r, w.bills.reindex(r.index), 0.0001 * times)


NEARBY = {
    "M1": {"TLT for IEF": {"bond": "TLT"}, "last 4 days": {"days": 4}, "drift 0–2": {"top": 0.02}, "70/30 fund": {"target": 0.7}},
    "V1": {"−0.25×": {"size": 0.25}, "VIX < 0.95 VIX3M": {"ratio": 0.95}, "a day later": {"late": 1}, "VIX < 20": {"top": 20}},
    "U1": {"−1…+2": {"after": 2}, "−2…+3": {"before": 2}, "−1…+4": {"after": 4}, "QQQ": {"symbol": "QQQ"}},
}


def without_best(ret: pd.Series, bills: pd.Series, n: int = 10) -> float:
    ex = (ret - bills.reindex(ret.index))
    return stats(ret.drop(ex.nlargest(n).index), bills, 252)["sharpe"]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--prices", type=Path, required=True)
    ap.add_argument("--vix", type=Path, required=True)
    ap.add_argument("--json", type=Path)
    a = ap.parse_args()
    w = World(a.prices, a.vix)
    out: dict = {}
    print(line("SPY", parts(w.ret("SPY").dropna()["2002-08":], w.bills, 252)))
    for name, fn in (("M1", m1), ("V1", v1), ("U1", u1)):
        one, two = parts(fn(w), w.bills, 252), parts(fn(w, 2), w.bills, 252)
        after = stats(fn(w)[PAPER_END[name]:], w.bills, 252)["sharpe"]
        checks = rule1(one, two) | {"after the paper ≥ .5": after >= 0.5}
        print(line(name, one))
        print(line(f"{name} ×2 costs", two))
        print(f"  {fn(w).index[0].date()} → {fn(w).index[-1].date()}, after the paper {after:.2f}, without its ten best days "
              f"{without_best(fn(w), w.bills):.2f} | {'PASS' if all(checks.values()) else 'FAIL'} {[k for k, v in checks.items() if not v]}")
        out[name] = {"x1": one, "x2": two, "after_paper": after, "checks": checks}
        for label, kw in NEARBY[name].items():
            print(line(f"  {label}", parts(fn(w, **kw), w.bills, 252)))
    if a.json:
        a.json.write_text(json.dumps(out, indent=1, default=float))


if __name__ == "__main__":
    main()
