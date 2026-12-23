"""Round 11: the fast crypto trend's rule (28-day return above zero, checked weekly) on Bitcoin before 2017-09 and on all other coins.

Usage: uv run python scripts/coin_trend_lab.py --archive DIR   (DIR from scripts/binance_archive.py)
"""
from __future__ import annotations

import argparse
import sys
from datetime import date
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.engine.corebook.sleeves import week_ends  # noqa: E402
from app.engine.cryptobook import universe  # noqa: E402
from app.providers import http  # noqa: E402
from app.providers.stocks import fetch_yahoo_chart  # noqa: E402
from scripts.crypto_lab import load  # noqa: E402

RECENT = "2023-12-23"
LOOKBACK = 28


def bitstamp(start: str, end: str) -> pd.Series:
    out, at, stop = {}, int(pd.Timestamp(start, tz="UTC").timestamp()), int(pd.Timestamp(end, tz="UTC").timestamp())
    while at <= stop:
        rows = http.get("https://www.bitstamp.net/api/v2/ohlc/btcusd/", params={"step": 86400, "limit": 1000, "start": at}).json()["data"]["ohlc"]
        out |= {pd.Timestamp(int(r["timestamp"]), unit="s"): float(r["close"]) for r in rows}
        at = max(int(r["timestamp"]) for r in rows) + 86400
    return pd.Series(out).sort_index()[:end]


def run(closes: pd.DataFrame, want: pd.DataFrame, bills: pd.Series, side: float) -> pd.Series:
    """Daily returns: `want` decided at each week's last close, traded at the next close; a coin that stops trading becomes cash."""
    r = closes.pct_change(fill_method=None).fillna(0.0)
    decided = {d: want.loc[d] for d in week_ends(want.index)}
    w, out, due = pd.Series(0.0, closes.columns), [], None
    for day in closes.index:
        g = 1 + float((w * r.loc[day]).sum()) + (1 - w.sum()) * bills.get(day, 0.0)
        w = w * (1 + r.loc[day]) / g
        w[closes.loc[day].isna()] = 0.0
        if due is not None:
            new = due.where(closes.loc[day].notna(), 0.0)
            g *= 1 - float((new - w).abs().sum()) * side
            w, due = new.astype(float), None
        if day in decided:
            due = decided[day]
        out.append(g - 1)
    return pd.Series(out, closes.index)


def line(name: str, r: pd.Series, bills: pd.Series) -> None:
    def sharpe(x: pd.Series) -> float:
        ex = x - bills.reindex(x.index).fillna(0.0)
        return float(ex.mean() / ex.std() * 365 ** 0.5)
    curve = (1 + r).cumprod()
    text = f"  {name:22} a year {curve.iloc[-1] ** (365 / len(r)) - 1:+7.1%}  Sharpe {sharpe(r):.2f}  worst {(curve / curve.cummax().clip(lower=1) - 1).min():.1%}"
    if r.index[-1] > pd.Timestamp(RECENT):
        text += f"  older {sharpe(r[:RECENT]):.2f}  recent {sharpe(r[RECENT:]):.2f}"
    print(text)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--archive", type=Path, required=True)
    rate = fetch_yahoo_chart("^IRX", date(2011, 1, 1))["close"]
    bills = (rate[rate < 20] / 100 / 365).resample("D").ffill()
    btc = bitstamp("2011-08-20", "2017-08-31").to_frame("BTC")
    print(f"A: Bitcoin 2012-01-01 → {btc.index[-1].date()}, {btc.index.to_series().diff().dt.days.max():.0f} day(s) is the longest gap")
    up = (btc > btc.shift(LOOKBACK)).astype(float)
    for side in (0.005, 0.002):
        line(f"trend, {side:.1%} a side", run(btc["2012":], up["2012":], bills, side), bills)
    line("held", btc["BTC"].pct_change()["2012":], bills)

    closes, volume = load(ap.parse_args().archive)
    others = [c for c in closes if c.split("#")[0] not in ("BTC", "ETH")]
    closes, volume = closes[others], volume[others]
    members = universe.eligible(closes, volume, 50, 90, 0.0)
    start = members.sum(axis=1).ge(20).idxmax()                  # the first day with at least 20 of them
    used = members.columns[members.any()]
    closes, members = closes[used], members[used]
    equal = members.div(members.sum(axis=1).clip(lower=1), axis=0).astype(float)
    up = (closes > closes.shift(LOOKBACK)).astype(float)
    print(f"B: {len(used)} other coins, {start.date()} → {closes.index[-1].date()}")
    for side in (0.002, 0.004):
        line(f"trend, {side:.1%} a side", run(closes[start:], (equal * up)[start:], bills, side), bills)
        line(f"held, {side:.1%} a side", run(closes[start:], equal[start:], bills, side), bills)


if __name__ == "__main__":
    main()
