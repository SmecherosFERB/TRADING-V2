"""S&P 500 members' daily bars, 2007 → 2016, from the monthly all-stock files (raw prices, splits repaired).

Usage:  uv run python scripts/day_store.py --days DIR --members CSV --until 2017-06 --out DIR     → OUT/stocks/<ticker>.parquet
Research only: the files come from a public copy of vendor data and are never shipped with the app.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pandas as pd  # noqa: E402

from scripts.account_lab import Members  # noqa: E402
from scripts.news_drift_lab import repair  # noqa: E402

# spin-offs, special dividends and reverse splits the price repair can't tell from news: the history is cut there
CUTS = {"AIG": "2009-07-01", "SNV": "2014-05-19", "DYN": "2010-05-25", "BRK-B": "2010-01-21", "MO": "2008-03-31",
        "SLM": "2014-05-01", "NI": "2015-07-02", "WY": "2010-07-20", "ITT": "2011-11-01", "TWC": "2009-03-09",
        "WEN": "2008-09-30", "SSP": "2008-07-16", "PLD": "2011-06-03"}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--days", type=Path, required=True)
    ap.add_argument("--members", type=Path, required=True)
    ap.add_argument("--until", default="2017-06", help="last month to read")
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    files = [p for p in sorted(a.days.glob("*.parquet")) if p.stem <= a.until]
    df = pd.concat([pd.read_parquet(p, columns=["ticker", "d", "o", "h", "l", "c", "v", "dv"]) for p in files])
    df["d"] = pd.to_datetime(df["d"])
    df["ticker"] = df["ticker"].str.replace(".", "-", regex=False)
    m = Members(a.members)
    last = df["d"].max()
    first = df["d"].min()
    ever = set(m.on(first)).union(*(s for d, s in zip(m.dates, m.sets, strict=True) if first <= d <= last))
    folder = a.out / "stocks"
    folder.mkdir(parents=True, exist_ok=True)
    found = set()
    for t, g in df[df["ticker"].isin(ever | {"SPY"})].groupby("ticker"):
        g = repair(g)
        found.add(t)
        if t in CUTS:
            g["life"] += (g["d"] >= pd.Timestamp(CUTS[t])).to_numpy() * 100
        for life, x in g.groupby("life"):
            if len(x) < 60:
                continue
            out = x.set_index("d")[["o", "h", "l", "c", "v"]].set_axis(["open", "high", "low", "close", "volume"], axis=1).rename_axis("date")
            out.to_parquet(folder / (t + (f"#{life + 1}" if life else "") + ".parquet"))
    print(f"{len(found)} of {len(ever)} members found, missing e.g. {sorted(ever - found)[:25]}")


if __name__ == "__main__":
    main()
