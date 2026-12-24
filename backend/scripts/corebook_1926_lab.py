"""Round 17: the Core book's two stock rules on the US market of 1927-1986 (Kenneth French's data library).

Usage: uv run python scripts/corebook_1926_lab.py --file F-F_Research_Data_Factors_daily_CSV.zip
"""
from __future__ import annotations

import argparse
import io
import sys
import zipfile
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.engine.corebook.simulate import simulate  # noqa: E402
from app.engine.corebook.sleeves import equity, trend  # noqa: E402

ERAS = (("1927-07-01", "1956-12-31"), ("1957-01-01", "1986-12-31"), ("1987-01-01", None))


def market(file: Path) -> tuple[pd.DataFrame, pd.Series]:
    with zipfile.ZipFile(file) as z:
        text = z.read(z.namelist()[0]).decode("latin-1").splitlines()
    head = next(i for i, x in enumerate(text) if x.replace(" ", "").startswith(",Mkt-RF"))
    rows = [text[head], *[x for x in text[head + 1:] if x[:8].strip().isdigit() and len(x.split(",")[0].strip()) == 8]]
    d = pd.read_csv(io.StringIO("\n".join(rows)), index_col=0)
    d.index = pd.to_datetime(d.index.astype(str), format="%Y%m%d")
    d.columns = [c.strip() for c in d.columns]
    bills = d["RF"] / 100
    return pd.DataFrame({"SPY": (1 + d["Mkt-RF"] / 100 + bills).cumprod() * 100}), bills


def stats(eq: pd.Series, bills: pd.Series) -> dict:
    """By calendar years: until 1952 the exchange was open on Saturdays, about 290 days a year."""
    r = eq.pct_change().dropna()
    years = (r.index[-1] - r.index[0]).days / 365.25
    ex, curve = r - bills.reindex(r.index), (1 + r).cumprod()
    return {"a_year": curve.iloc[-1] ** (1 / years) - 1, "sharpe": ex.mean() / ex.std() * (len(r) / years) ** 0.5,
            "worst": (curve / curve.cummax().clip(lower=1.0) - 1).min()}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--file", type=Path, required=True)
    px, bills = market(ap.parse_args().file)
    print(f"{px.index[0].date()} to {px.index[-1].date()}, {len(px)} days")
    rules = {"E equity": equity(px), "T trend": trend(px, cap=1.0)}
    for a, b in ERAS:
        hold = stats(px["SPY"][a:b], bills)
        print(f"\n{a[:4]}–{(b or str(px.index[-1].date()))[:4]}  holding: {hold['a_year']:+.1%} a year, Sharpe {hold['sharpe']:.2f}, worst drop {hold['worst']:.1%}")
        for name, w in rules.items():
            for side in (0.0005, 0.0025):
                s = stats(simulate(px[a:b], w[a:b], {"SPY": side}, bills[a:b]).equity, bills)
                verdict = "" if side > 0.0005 else "  PASS" if s["sharpe"] >= hold["sharpe"] and s["worst"] >= hold["worst"] * 2 / 3 else "  fail"
                print(f"  {name:9} at {side:.2%}: {s['a_year']:+.1%} a year, Sharpe {s['sharpe']:.2f}, worst drop {s['worst']:.1%}{verdict}")


if __name__ == "__main__":
    main()
