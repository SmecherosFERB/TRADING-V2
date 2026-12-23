"""Candidate P1: drift after news on every US stock, dead ones included, 2004 → 2026-03.

Event: opens ≥ 5% above the last close, closes above its open, volume ≥ 3× its 50-day average, price ≥ $5 and ≥ $10M a
day (50-day median before the event). Bought at the next open, sold at the close 40 trading days later; 20 slots of 5%.

Usage:  uv run python scripts/news_drift_lab.py --days DIR --etfs DIR [--json out.json]
DIR holds monthly parquet files with columns ticker, d, o, h, l, c, v, dv (raw prices, regular session).
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from scripts.edge_stats import CUT, bill_returns, line, parts, rule1  # noqa: E402

START = pd.Timestamp("2004-01-01")
GAP, VOLUME, HOLD, SLOTS, COST = 0.05, 3.0, 40, 20, 0.001
FORWARD = np.array([1.5, 2, 3, 4, 5, 6, 7, 8, 10, 12, 15, 20, 25, 30, 40, 50])
REVERSE = np.array([2, 3, 4, 5, 6, 7, 8, 10, 12, 15, 20, 25, 30, 35, 40, 50, 75, 100])


TEST_TICKERS = r"^(?:Z[A-Z]ZZ|ZXYZ|ZBZX|ZTST|ZIEXT|ZEXIT|[A-Z]*TEST)"   # exchanges' own fake symbols (ZVZZT, NTEST.A, …)


def split_factor(before: float, first: float, volume_ratio: float) -> float:
    """What the price must be multiplied with from this day on: N after an N-for-1 split, 1/N after a reverse one.
    News moves prices too, but with a volume burst; a split only scales the share count."""
    if not (before > 0 and first > 0):
        return 1.0
    down = before / first
    near = FORWARD[np.abs(down / FORWARD - 1).argmin()]
    if abs(down / near - 1) < 0.03 and volume_ratio < near * 3:
        return float(near)
    near = REVERSE[np.abs(1 / down / REVERSE - 1).argmin()]
    if abs(1 / down / near - 1) < 0.06 and volume_ratio < 1.5:
        return float(1 / near)
    return 1.0


def repair(df: pd.DataFrame) -> pd.DataFrame:
    """Prices (and volume) of one stock on one scale; a pause of more than 10 days starts another stock (`life`)."""
    df = df.sort_values("d")
    o, c, v = (df[x].to_numpy(float) for x in "ocv")
    usual = pd.Series(v).rolling(20, min_periods=5).median().shift(1).to_numpy()
    jump = np.ones(len(df))
    big = np.flatnonzero((o[1:] / c[:-1] > 1.4) | (o[1:] / c[:-1] < 0.72)) + 1
    for i in big:
        jump[i] = split_factor(c[i - 1], o[i], v[i] / usual[i] if usual[i] > 0 else 99.0)
    k = np.cumprod(jump)
    life = (df["d"].diff() > pd.Timedelta(days=14)).cumsum().to_numpy()
    return df.assign(o=o * k, c=c * k, h=df["h"] * k, l=df["l"] * k, v=v / k, raw=c, life=life)


def load(folder: Path) -> pd.DataFrame:
    cols = ["ticker", "d", "o", "h", "l", "c", "v", "dv"]
    df = pd.concat([pd.read_parquet(p, columns=cols) for p in sorted(folder.glob("*.parquet")) if p.stem >= "2003-06"])
    df["d"] = pd.to_datetime(df["d"])
    # only stocks that were ever liquid enough: the rest can't have an event
    big = df.loc[df["dv"] >= 1e7, "ticker"].value_counts()
    df = df[df["ticker"].isin(big[big >= 25].index) & ~df["ticker"].str.match(TEST_TICKERS)]
    df = pd.concat([repair(g) for _, g in df.groupby("ticker", sort=False)])
    df["id"] = df["ticker"] + "#" + df["life"].astype(str)
    return df.sort_values(["id", "d"]).reset_index(drop=True)


def events(df: pd.DataFrame) -> pd.DataFrame:
    g = df.groupby("id", sort=False)
    before = g["c"].shift(1)
    usual = g["v"].transform(lambda x: x.shift(1).rolling(50, min_periods=50).mean())
    money = g["dv"].transform(lambda x: x.shift(1).rolling(50, min_periods=50).median())
    ratio = df["v"] / usual
    hit = (df["o"] / before - 1 >= GAP) & (df["c"] > df["o"]) & (ratio >= VOLUME) & (df["raw"] >= 5) & (money >= 1e7) & (df["d"] >= START)
    return df[hit].assign(ratio=ratio[hit])[["d", "id", "ratio"]].sort_values(["d", "ratio"], ascending=[True, False])


def replay(df: pd.DataFrame, ev: pd.DataFrame, rf: pd.Series, cost: float) -> tuple[pd.Series, pd.DataFrame]:
    """(daily returns, trades). Each trade is 5% of the equity of the day; without 40 more days it ends at the last close."""
    days = pd.DatetimeIndex(np.sort(df.loc[df["d"] >= START, "d"].unique()))
    at = {d: i for i, d in enumerate(days)}
    paths = {k: v for k, v in df[df["id"].isin(set(ev["id"]))].groupby("id")}
    today: dict[int, list] = {}
    for e in ev.itertuples():
        p = paths[e.id]
        i = int(p["d"].searchsorted(e.d)) + 1
        leg = p.iloc[i:i + HOLD]
        if len(leg):
            today.setdefault(at[leg["d"].iloc[0]], []).append((e, leg))
    equity, cash, held, rets, trades = 1.0, 1.0, {}, np.zeros(len(days)), []
    bills = rf.reindex(days).fillna(0.0).to_numpy()
    for t in range(len(days)):
        cash *= 1 + bills[t]
        for e, leg in today.get(t, []):
            if e.id in held or len(held) >= SLOTS:
                continue
            stake = min(equity / SLOTS, cash)
            cash -= stake
            held[e.id] = {"units": stake * (1 - cost) / float(leg["o"].iloc[0]), "leg": leg, "k": 0, "price": 0.0, "stake": stake, "e": e}
        for key in list(held):
            h = held[key]
            leg = h["leg"]
            if h["k"] < len(leg) and leg["d"].iloc[h["k"]] <= days[t]:
                h["price"] = float(leg["c"].iloc[h["k"]])
                h["k"] += 1
            if h["k"] >= len(leg):
                got = h["units"] * h["price"] * (1 - cost)
                cash += got
                trades.append({"id": key, "event": h["e"].d, "ret": got / h["stake"] - 1, "days": len(leg)})
                del held[key]
        now = cash + sum(h["units"] * h["price"] for h in held.values())
        rets[t], equity = now / equity - 1, now
    return pd.Series(rets, days), pd.DataFrame(trades)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--days", type=Path, required=True)
    ap.add_argument("--etfs", type=Path, required=True)
    ap.add_argument("--json", type=Path)
    a = ap.parse_args()
    rf = bill_returns(a.etfs)
    df = load(a.days)
    ev = events(df)
    print(f"{df['id'].nunique()} stocks, {len(ev)} events, {ev['d'].min().date()} → {ev['d'].max().date()}")
    spy = df[df["ticker"] == "SPY"].set_index("d")["c"].pct_change().loc[START:].fillna(0.0)
    print(line("SPY (no dividends)", parts(spy, rf, 252)))
    out = {}
    for k in (1, 2):
        ret, trades = replay(df, ev, rf, COST * k)
        out[f"x{k}"] = parts(ret, rf, 252)
        print(line(f"P1 costs ×{k}", out[f"x{k}"]))
        for name, t in (("older", trades[trades["event"] < CUT]), ("recent", trades[trades["event"] >= CUT])):
            print(f"  {name}: {len(t)} trades, average {t['ret'].mean() * 100:+.2f}%, median {t['ret'].median() * 100:+.2f}%, winners {(t['ret'] > 0).mean():.0%}")
        if k == 1:
            both = pd.concat([ret, spy], axis=1).dropna()
            print(f"  correlation with SPY {both.corr().iloc[0, 1]:.2f}")
    checks = rule1(out["x1"], out["x2"])
    out["rule1"] = checks
    print(f"  rule 1: {'PASS' if all(checks.values()) else 'fail'} {checks}")
    if a.json:
        a.json.write_text(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
