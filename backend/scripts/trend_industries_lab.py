"""Round 19: the Core book's trend part on ten US industries since 1926 (Kenneth French's data library) in place of its ten funds.

Usage: uv run python scripts/trend_industries_lab.py --file F-F_Research_Data_Factors_daily_CSV.zip --industries 10_Industry_Portfolios_daily_CSV.zip
"""
from __future__ import annotations

import argparse
import io
import sys
import zipfile
from itertools import takewhile
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.engine.corebook.simulate import simulate  # noqa: E402
from app.engine.corebook.sleeves import TREND_ASSETS, trend  # noqa: E402
from scripts.corebook_1926_lab import ERAS, market, stats  # noqa: E402


def industries(file: Path) -> pd.DataFrame:
    """Value-weighted industry prices, under the names of the trend part's ten funds."""
    with zipfile.ZipFile(file) as z:
        text = z.read(z.namelist()[0]).decode("latin-1").splitlines()
    head = next(i for i, x in enumerate(text) if x.startswith(",NoDur"))              # the first table is the value-weighted one
    d = pd.read_csv(io.StringIO("\n".join([text[head], *takewhile(str.strip, text[head + 1:])])), index_col=0)
    d.index = pd.to_datetime(d.index.astype(str).str.strip(), format="%Y%m%d")
    if (d <= -99).any().any():
        raise SystemExit("missing days in the file")
    d.columns = list(TREND_ASSETS)
    return (1 + d / 100).cumprod() * 100


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--file", type=Path, required=True)
    ap.add_argument("--industries", type=Path, required=True)
    args = ap.parse_args()
    (_, bills), px = market(args.file), industries(args.industries)
    bills = bills.reindex(px.index).ffill()
    w = trend(px)
    equal = pd.DataFrame(1 / px.shape[1], px.index, px.columns)
    months = pd.DatetimeIndex(pd.Series(px.index, px.index).groupby(px.index.to_period("M")).max())
    print(f"{px.index[0].date()} to {px.index[-1].date()}, {len(px)} days")
    for a, b in ERAS:
        print(f"\n{a[:4]}–{(b or str(px.index[-1].date()))[:4]}, on average {w[a:b].sum(axis=1).mean():.0%} invested")
        for side in (0.0005, 0.0025):
            cost = dict.fromkeys(px.columns, side)
            hold = stats(simulate(px[a:b], equal[a:b], cost, bills[a:b], band=0.0, checks=months).equity, bills)
            s = stats(simulate(px[a:b], w[a:b], cost, bills[a:b]).equity, bills)
            verdict = "" if side > 0.0005 else "  PASS" if s["sharpe"] >= hold["sharpe"] and s["worst"] >= hold["worst"] * 2 / 3 else "  fail"
            for name, x in (("holding", hold), ("trend", s)):
                print(f"  {name:8} at {side:.2%}: {x['a_year']:+.1%} a year, Sharpe {x['sharpe']:.2f}, worst drop {x['worst']:.1%}{verdict if name == 'trend' else ''}")


if __name__ == "__main__":
    main()
