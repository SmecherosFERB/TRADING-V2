"""Round 4 of the new-edges program: six monthly stock factors on every US stock since 2007, dead ones included.

Usage:  uv run python scripts/factor_race.py --days DIR --etfs DIR --directory nasdaqtraded.txt [--json out.json] [--out returns.pkl]
The directory (nasdaqtrader.com) says which of today's tickers are funds; funds that no longer exist are recognised by
moving with a living one. Research data only; nothing of it ships with the app.
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from scripts.edge_stats import CUT, bill_returns, line, parts  # noqa: E402
from scripts.news_drift_lab import load  # noqa: E402

LIST, HOLD, YEAR, MONTH, COST, TWIN = 500, 50, 252, 21, 0.001, 0.95


def wide(df: pd.DataFrame, col: str) -> pd.DataFrame:
    return df.pivot(index="d", columns="id", values=col).astype("float32")


def busy(df: pd.DataFrame) -> pd.DataFrame:
    """Only tickers that were ever among the 1,000 busiest at a month end (funds included): the rest can't be listed."""
    usual = df.groupby("id", sort=False)["dv"].transform(lambda x: x.rolling(50, min_periods=50).median())
    month = df["d"].dt.to_period("M")
    last = df["d"] == df.groupby(month)["d"].transform("max")
    rank = usual[last].groupby(month[last]).rank(ascending=False)
    return df[df["id"].isin(set(df.loc[rank[rank <= 1000].index, "id"]))]


def funds(ids: pd.Index, moves: pd.DataFrame, directory: Path) -> set[str]:
    """Funds among `ids`: marked as such today, or gone and moving with a living fund (|correlation| ≥ 0.95 in any year)."""
    d = pd.read_csv(directory, sep="|").dropna(subset=["Symbol"])
    marked = set(d.loc[d["ETF"] == "Y", "Symbol"])
    known = set(d["Symbol"])
    out = {i for i in ids if i.split("#")[0] in marked}
    gone = [i for i in ids if i.split("#")[0] not in known]
    refs = [i for i in moves.columns if i.split("#")[0] in marked]
    print(f"{len(ids)} tickers, {len(out)} living funds, {len(gone)} gone tickers to check", flush=True)
    for _, m in moves.groupby(moves.index.year):
        a, b = m[gone], m[refs]
        a, b = a.loc[:, a.count() >= 60], b.loc[:, b.count() >= 0.9 * len(m)]
        if a.empty or b.empty:
            continue
        z = lambda x: ((x - x.mean()) / x.std()).fillna(0.0)   # noqa: E731
        n = a.notna().sum()
        c = (z(a).T @ z(b)).div(n - 1, axis=0).abs().max(axis=1)
        out |= set(c[c >= TWIN].index)
    return out


def scores(c: pd.DataFrame, r: pd.DataFrame) -> dict[str, pd.Series]:
    """Every factor at the last row of a year of closes (higher = bought)."""
    momentum = c.iloc[-1 - MONTH] / c.iloc[0] - 1
    vol = r.std()
    month = c.iloc[-1] / c.iloc[-1 - MONTH] - 1
    smooth = momentum / vol
    return {"S1 momentum": momentum, "S2 smooth momentum": smooth, "S3 low volatility": -vol,
            "S4 near 52-week high": c.iloc[-1] / c.max(), "S5 reversal in winners": (-month).where(momentum > 0),
            "S6 smooth + calm": smooth.rank(pct=True) + (-vol).rank(pct=True)}


def replay(picks: dict[pd.Timestamp, list[str]], moves: pd.DataFrame, cost: float) -> pd.Series:
    """Equal parts, traded at the close after the pick; a stock that stops trading stays at its last price as cash."""
    days, out = moves.index, []
    held = pd.Series(dtype=float)
    plan = {days[days.get_loc(d) + 1]: p for d, p in picks.items() if days.get_loc(d) + 1 < len(days)}
    start = min(plan)
    for d in days[days >= start]:
        got = 0.0
        if len(held):
            grown = held * (1 + moves.loc[d, held.index].fillna(0.0).astype(float))
            got = float(grown.sum() - held.sum())
            held = grown / (1 + got)
        if d in plan:
            new = pd.Series(1 / len(plan[d]), index=plan[d])
            traded = new.sub(held, fill_value=0.0).abs().sum()
            got -= float(traded) * cost
            held = new
        out.append(got)
    return pd.Series(out, days[days >= start])


def above(a: pd.Series, b: pd.Series) -> dict:
    x = (a - b).dropna()
    t = lambda v: float(v.mean() / v.std() * math.sqrt(len(v)))   # noqa: E731
    return {"t": t(x), "older": float(x[x.index < CUT].mean() * 252), "recent": float(x[x.index >= CUT].mean() * 252)}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    for x in ("days", "etfs", "directory"):
        ap.add_argument(f"--{x}", type=Path, required=True)
    ap.add_argument("--json", type=Path)
    ap.add_argument("--out", type=Path, help="daily returns, for the whole-account test")
    a = ap.parse_args()
    rf = bill_returns(a.etfs)
    df = busy(load(a.days))
    close, money, raw = wide(df, "c"), wide(df, "dv").rolling(50, min_periods=50).median(), wide(df, "raw")
    moves = close.pct_change(fill_method=None)
    # a missing day in between is a day without enough trading, not a delisting: the next move spans it
    filled = close.ffill(limit=5)
    moves = moves.where(moves.notna(), filled.pct_change(fill_method=None)).where(close.notna())
    fund = funds(close.columns, moves, a.directory)
    close, money, raw, moves = (x.drop(columns=list(fund)) for x in (close, money, raw, moves))
    ends = pd.Series(close.index, index=close.index).groupby(close.index.to_period("M")).max()
    picks: dict[str, dict] = {}
    for d in ends:
        i = close.index.get_loc(d)
        if i < YEAR:
            continue
        ok = (raw.iloc[i] >= 5) & (close.iloc[i - YEAR:i + 1].count() >= YEAR - 5) & money.iloc[i].notna()
        names = money.iloc[i][ok].nlargest(LIST).index
        c = filled[names].iloc[i - YEAR:i + 1]
        r = moves[names].iloc[i - YEAR + 1:i + 1]
        fine = (r.max() <= 1.0) & (r.min() >= -0.6) & c.iloc[0].notna()
        names, c, r = names[fine], c.loc[:, fine], r.loc[:, fine]
        picks.setdefault("All 500", {})[d] = list(names)
        for k, s in scores(c, r).items():
            picks.setdefault(k, {})[d] = list(s.dropna().nlargest(HOLD).index)
    print(f"{len(fund)} funds left out; {len(picks['All 500'])} months from {min(picks['All 500']).date()}, "
          f"{np.mean([len(v) for v in picks['All 500'].values()]):.0f} stocks on average; list on the first day, e.g. {picks['All 500'][min(picks['All 500'])][:40]}")
    keep, out = {}, {}
    for k, p in picks.items():
        ret = {m: replay(p, moves, COST * m) for m in (1, 2)}
        keep[k] = ret[1]
        res = {m: parts(ret[m], rf, 252) for m in ret}
        print(line(k, res[1]))
        out[k] = {"x1": res[1], "x2": res[2]}
        if k == "All 500":
            base = ret
            continue
        ex = {m: above(ret[m], base[m]) for m in ret}
        ok = ex[1]["t"] >= 3 and all(ex[m][x] > 0 for m in ex for x in ("older", "recent"))
        out[k] |= {"above": ex, "pass": ok}
        print(f"    above the 500: t {ex[1]['t']:+.2f}, a year older {ex[1]['older'] * 100:+.1f}% recent {ex[1]['recent'] * 100:+.1f}% | ×2: "
              f"{ex[2]['older'] * 100:+.1f}% / {ex[2]['recent'] * 100:+.1f}% → {'PASS' if ok else 'fail'}", flush=True)
        worst = max(((moves.loc[d:d + pd.Timedelta(days=31), v].max().max(), d) for d, v in p.items()), key=lambda x: x[0])
        print(f"    biggest one-day move held: {worst[0] * 100:+.0f}% after {worst[1].date()}")
    if a.json:
        a.json.write_text(json.dumps(out, indent=1))
    if a.out:
        pd.to_pickle(keep, a.out)


if __name__ == "__main__":
    main()
