"""Candidates I1 (SPY) and I2 (QQQ): intraday momentum, 2007 → 2026-03, 1-minute bars.

The day loop is vectorised for speed; tests/engine/test_intraday.py checks it against app/engine/intraday.py, which the
live app uses.  Usage: uv run python scripts/intraday_lab.py --bars DIR --etfs DIR [--json out.json]
DIR holds monthly parquet files with columns ticker, timestamp (UTC), open, high, low, close, volume.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from app.engine.intraday import CLOSE, DAYS, DECISIONS, OPEN, TARGET_VOL, minute_of, session  # noqa: E402
from scripts.edge_stats import bill_returns, line, parts, rule1, stats  # noqa: E402

COST = 0.00005                              # per side: half a basis point
AFTER_PAPER = pd.Timestamp("2024-05-01")    # its sample ends in April 2024


def load(folder: Path, ticker: str) -> pd.DataFrame:
    df = pd.concat([d[d["ticker"] == ticker] for d in map(pd.read_parquet, sorted(folder.glob("*.parquet")))])
    df = df.set_index("timestamp").tz_convert("America/New_York").drop(columns="ticker").sort_index()
    return session(df[~df.index.duplicated()])


def grids(bars: pd.DataFrame) -> dict[str, np.ndarray]:
    """One row per session, one column per minute; a minute without trades carries the last price."""
    days, where = np.unique(bars.index.tz_localize(None).normalize(), return_inverse=True)
    at = minute_of(bars.index) - OPEN

    def grid(x) -> np.ndarray:
        g = np.full((len(days), CLOSE - OPEN), np.nan)
        g[where, at] = x
        return g

    close = pd.DataFrame(grid(bars["close"])).ffill(axis=1).to_numpy()
    volume = np.nan_to_num(grid(bars["volume"]))
    typical = np.nan_to_num(grid((bars["high"] + bars["low"] + bars["close"]) / 3))
    traded = np.cumsum(volume, axis=1)
    with np.errstate(invalid="ignore", divide="ignore"):
        vwap = np.cumsum(typical * volume, axis=1) / traded
    last = np.zeros(len(days), dtype=int)
    np.maximum.at(last, where, at)
    return {"days": pd.DatetimeIndex(days), "open": grid(bars["open"]), "close": close, "vwap": vwap, "last": last}


def backtest(bars: pd.DataFrame, max_size: float, cost: float, window: int = DAYS, decisions: tuple[int, ...] = DECISIONS,
             late: int = 0) -> pd.DataFrame:
    """Per session: `ret` (profit ÷ capital, intraday only), `trades`, `long` and `short` parts of the profit.
    `late`: minutes between the decision and the fill (0 = the open of the decision minute)."""
    g = grids(bars)
    first, final = g["open"][:, 0], g["close"][np.arange(len(g["days"])), g["last"]]
    marks = [m - OPEN for m in decisions]
    dist = np.abs(g["close"][:, [m - 1 for m in marks]] / first[:, None] - 1)
    rows = []
    for i in range(max(DAYS, window) + 1, len(g["days"])):
        r = np.diff(final[i - DAYS - 1:i]) / final[i - DAYS - 1:i - 1]
        k = min(max_size, TARGET_VOL / r.std(ddof=1))
        usual = dist[i - window:i].mean(axis=0)
        up, low = max(first[i], final[i - 1]) * (1 + usual), min(first[i], final[i - 1]) * (1 - usual)
        shares, held, since, fees, side, trades = k / first[i], 0, 0.0, 0.0, {1: 0.0, -1: 0.0}, 0
        for j, m in enumerate(marks):
            if m > g["last"][i]:
                break
            p, v = g["close"][i, m - 1], g["vwap"][i, m - 1]
            want = 1 if p > max(up[j], v) else -1 if p < min(low[j], v) else 0
            if want != held:
                at = m + late
                fill = g["open"][i, at] if not np.isnan(g["open"][i, at]) else g["close"][i, at - 1]
                if held:
                    side[held] += held * (fill - since) * shares
                fees += abs(want - held) * fill * shares * cost
                trades += 1
                held, since = want, fill
        if held:
            side[held] += held * (final[i] - since) * shares
            fees += final[i] * shares * cost
        rows.append((g["days"][i], side[1] + side[-1] - fees, trades, side[1], side[-1], k))
    return pd.DataFrame(rows, columns=["day", "ret", "trades", "long", "short", "size"]).set_index("day")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--bars", type=Path, required=True)
    ap.add_argument("--etfs", type=Path, required=True)
    ap.add_argument("--tickers", nargs="+", default=["SPY", "QQQ"])
    ap.add_argument("--json", type=Path)
    a = ap.parse_args()
    rf = bill_returns(a.etfs)
    out = {}
    for t in a.tickers:
        bars = load(a.bars, t)
        print(f"\n{t}: {bars.index[0].date()} → {bars.index[-1].date()}")
        for cap in (1.0, 4.0):
            # nothing is held overnight, so the capital sits in T-bills: the profit comes on top of them
            runs = {k: backtest(bars, cap, COST * k) for k in (1, 2)}
            rets = {k: r["ret"] + rf.reindex(r.index).fillna(0.0) for k, r in runs.items()}
            x1, x2 = (parts(rets[k], rf, 252) for k in (1, 2))
            new = {k: stats(rets[k][rets[k].index >= AFTER_PAPER], rf, 252) for k in (1, 2)}
            checks = {**rule1(x1, x2), "after the paper > 0": new[1]["sharpe"] > 0}
            r = runs[1]
            name = f"{t} max {cap:.0%}"
            out[name] = {"x1": x1, "x2": x2, "after_paper": new, "rule1": checks,
                         "by_year": {int(y): round(float(v), 4) for y, v in r["ret"].groupby(r.index.year).sum().items()},
                         "long": float(r["long"].sum()), "short": float(r["short"].sum()), "trades_a_day": float(r["trades"].mean())}
            print(line(name, x1), "\n" + line("  costs ×2", x2))
            print(f"  after the paper (2024-05 →): Sharpe {new[1]['sharpe']:.2f}, at ×2 {new[2]['sharpe']:.2f}, {new[1]['cagr'] * 100:+.1f}% a year")
            print(f"  rule 1: {'PASS' if all(checks.values()) else 'fail'} {checks}")
            print(f"  sum of profit: long {r['long'].sum():+.2f}, short {r['short'].sum():+.2f}; {r['trades'].mean():.2f} trades a day; "
                  f"average size {r['size'].mean():.2f}\n  by year {out[name]['by_year']}", flush=True)
    if a.json:
        a.json.write_text(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
