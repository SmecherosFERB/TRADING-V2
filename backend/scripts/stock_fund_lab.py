"""Round 21: which stock fund the Core book's equity part should hold: SPY, momentum (M, MTUM) or quality (Q, QUAL).

Usage: uv run python scripts/stock_fund_lab.py --momentum 6_Portfolios_ME_Prior_12_2_Daily_CSV.zip --quality 6_Portfolios_ME_OP_2x3_daily_CSV.zip
       --market F-F_Research_Data_Factors_daily_CSV.zip   (Kenneth French's data library; the funds come from Yahoo)
"""
from __future__ import annotations

import argparse
import io
import sys
import zipfile
from contextlib import contextmanager
from datetime import date
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.engine.corebook import sleeves  # noqa: E402
from app.engine.corebook.book import targets  # noqa: E402
from app.engine.corebook.simulate import simulate  # noqa: E402
from app.providers.stocks import fetch_yahoo_chart  # noqa: E402
from scripts import corebook_1926_lab as early  # noqa: E402
from scripts.corebook_history_lab import new_prices, old_prices, stats  # noqa: E402

START, FEE = "1987-05-18", 0.0075
FUNDS = {"M": ("MTUM", "2013-05-01", "BIG HiPRIOR"), "Q": ("QUAL", "2013-08-01", "BIG HiOP")}


def portfolio(file: Path, column: str) -> pd.Series:
    """Daily return of one value-weighted portfolio, the yearly charge taken off."""
    with zipfile.ZipFile(file) as z:
        text = z.read(z.namelist()[0]).decode("latin-1").splitlines()
    head = next(i for i, x in enumerate(text) if column.replace(" ", "") in x.replace(" ", ""))   # the first table is value-weighted
    rows = []
    for x in text[head + 1:]:
        if not x[:8].strip().isdigit():
            break
        rows.append(x)
    d = pd.read_csv(io.StringIO("\n".join([text[head], *rows])), index_col=0)
    d.index = pd.to_datetime(d.index.astype(str), format="%Y%m%d")
    d.columns = [c.replace(" ", "") for c in d.columns]
    r = d[column.replace(" ", "")]
    return r[r > -99] / 100 - FEE / 252


def joined(old: pd.Series, fund: pd.Series, since: str, index: pd.DatetimeIndex) -> pd.Series:
    """The portfolio until the fund exists, then the fund, as one price."""
    r = pd.concat([old[:since].iloc[:-1] if old.index.max() >= pd.Timestamp(since) else old, fund.pct_change(fill_method=None)[since:]])
    r = r[~r.index.duplicated(keep="last")]
    price = (1 + r).cumprod() * 100
    return price.reindex(index.union(price.index)).ffill().reindex(index)


@contextmanager
def equity_in(column: str):
    """The equity part holds `column`, judged on that fund's own prices."""
    before = sleeves.SLEEVES["equity"]
    sleeves.SLEEVES["equity"] = lambda c: before(c[[column]].rename(columns={column: "SPY"})).rename(columns={"SPY": column})
    try:
        yield
    finally:
        sleeves.SLEEVES["equity"] = before


def show(s: dict) -> str:
    return f"{s['a_year']:+.1%} {s['sharpe']:.3f} {s['worst']:.1%}"


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    for name in ("momentum", "quality", "market"):
        ap.add_argument(f"--{name}", type=Path, required=True)
    a = ap.parse_args()
    raw = {"M": portfolio(a.momentum, FUNDS["M"][2]), "Q": portfolio(a.quality, FUNDS["Q"][2])}
    (old, old_bills), (new, new_bills) = old_prices(), new_prices()
    funds = {k: fetch_yahoo_chart(f, date(2013, 1, 1))["close"] for k, (f, _, _) in FUNDS.items()}
    for k, r in raw.items():
        f = funds[k].pct_change(fill_method=None)[FUNDS[k][1]:]
        both = pd.concat([r, f], axis=1, join="inner").dropna()
        yearly = (1 + both).prod() ** (252 / len(both)) - 1
        print(f"{k}: {r.index[0].date()} to {r.index[-1].date()}; next to {FUNDS[k][0]} since {both.index[0].date()}: correlation {both.corr().iloc[0, 1]:.3f}, a year {yearly.iloc[0]:+.1%} (portfolio) {yearly.iloc[1]:+.1%} (fund)")
    for px in (old, new):
        for k in raw:
            px[k] = joined(raw[k], funds[k], FUNDS[k][1], px.index)

    print("\n(a) the book: a year, Sharpe above T-bills, worst drop")
    periods = [(old, old_bills, START, None), (new, new_bills, "2007-06-01", "2017-12-31"), (new, new_bills, "2018-01-01", None)]
    for side in (0.0005, 0.0010):
        for name in ("SPY", "M", "Q"):
            def run(px: pd.DataFrame, bills: pd.Series, start: str, name: str = name, side: float = side) -> pd.Series:
                with equity_in(name):
                    w = targets(px.drop(columns=[c for c in ("M", "Q") if c != name]))[start:]
                return simulate(px[start:], w, dict.fromkeys(w, side), bills[start:]).equity
            line = [show(stats(run(px, bills, s), bills, None, e)) for px, bills, s, e in periods]
            r = pd.concat([run(old, old_bills, START).pct_change().dropna(), run(new, new_bills, "2007-06-01").pct_change().dropna()])
            eq = pd.concat([pd.Series([1.0], [r.index[0] - pd.Timedelta(days=1)]), (1 + r).cumprod()])
            line.append(show(stats(eq, pd.concat([old_bills, new_bills]).groupby(level=0).first(), None, None)))
            print(f"  {side:.2%} {name:4}" + " | ".join(line))

    print("\n(b) the equity part alone, real funds only")
    for k, (fund, since, _) in FUNDS.items():
        real = pd.DataFrame({"SPY": new["SPY"], fund: funds[k]}).dropna()
        for c in real:
            w = sleeves.equity(real[[c]].rename(columns={c: "SPY"}))
            begin = real.index[252]
            print(f"  {since[:4]} {c:5} the rule {show(stats(simulate(real[[c]].rename(columns={c: 'SPY'})[begin:], w[begin:], {'SPY': 0.0005}, new_bills[begin:]).equity, new_bills, None, None))}"
                  f" | held {show(stats(real[c][begin:], new_bills, None, None))}")

    print("\n(c) the equity rule before 1987")
    market, bills = early.market(a.market)
    for lo, hi in early.ERAS[:2]:
        for name, price in (("all stocks", market["SPY"]), ("M", (1 + raw["M"]).cumprod() * 100)):
            p = pd.DataFrame({"SPY": price}).dropna()
            w = sleeves.equity(p)
            print(f"  {lo[:4]}-{hi[:4]} {name:10} the rule {show(early.stats(simulate(p[lo:hi], w[lo:hi], {'SPY': 0.0005}, bills[lo:hi]).equity, bills))} | held {show(early.stats(p['SPY'][lo:hi], bills))}")


if __name__ == "__main__":
    main()
