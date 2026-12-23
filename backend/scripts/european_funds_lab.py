"""Round 9: the Core book decided on US funds but bought in their European twins.

Usage: uv run python scripts/european_funds_lab.py --bars DIR   (DIR = the app's bars folder; the European prices are downloaded into it)
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.engine import funds  # noqa: E402
from app.engine.corebook.book import BILLS, align, targets  # noqa: E402
from app.engine.corebook.simulate import simulate  # noqa: E402
from app.engine.corebook.sleeves import COINS  # noqa: E402
from app.store import BarStore  # noqa: E402

START = "2019-03-01"


def european(px: pd.DataFrame, store: BarStore) -> pd.DataFrame:
    """The same table with each US fund's prices replaced by its twin's; the US fund stands in before the twin begins."""
    out = px.copy()
    for us, f in funds.EUROPEAN.items():
        b = store.load(funds.MARKET, f.symbol)["close"]
        jump = b.pct_change().abs()                       # IB01 changed its unit in its first days
        if (jump > 0.4).any():
            b = b[b.index > jump[jump > 0.4].index.max()]
        b = b.reindex(b.index.union(px.index)).ffill().reindex(px.index)
        first = b.first_valid_index()
        out[us] = pd.concat([(px[us][:first] * b[first] / px[us][first]).iloc[:-1], b[first:]])
    return out


def result(px: pd.DataFrame, want: pd.DataFrame, side: float, bills: pd.Series) -> str:
    cost = {c: 0.002 if c in COINS else side for c in want}
    r = simulate(px[START:], want[START:], cost, px[BILLS].pct_change(fill_method=None).fillna(0.0)[START:])
    extra = (r.equity.pct_change() - bills).dropna()
    return (f"{r.equity.iloc[-1] ** (252 / len(r.equity)) - 1:+.2%} a year, worst drop {(r.equity / r.equity.cummax() - 1).min():.1%}, "
            f"Sharpe above T-bills {extra.mean() / extra.std() * 252 ** 0.5:.2f}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--bars", required=True)
    store = BarStore(Path(ap.parse_args().bars))
    if failed := funds.refresh(store):
        sys.exit(f"no prices for {failed}")
    closes = {s: store.load("crypto" if s in COINS else "stocks", s)["close"] for s in (*funds.EUROPEAN, *COINS)}
    px = align(closes)
    want, eu, bills = targets(px), european(px, store), px[BILLS].pct_change(fill_method=None)
    for us, f in funds.EUROPEAN.items():
        b = store.load(funds.MARKET, f.symbol)["close"]
        m = pd.concat([px[us], b[b.pct_change().abs().fillna(0) < 0.4]], axis=1, keys=["us", "eu"], sort=True).dropna().resample("ME").last().pct_change().dropna()
        print(f"{us:4} {f.symbol:5} months {len(m):3} correlation {m[m.eu.abs() < 0.5].corr().iloc[0, 1]:.2f}")
    print("US funds, 0.05% a side      ", result(px, want, 0.0005, bills))
    print("US funds, 0.10% a side      ", result(px, want, 0.0010, bills))
    print("European funds, 0.10% a side", result(eu, want, 0.0010, bills))


if __name__ == "__main__":
    main()
