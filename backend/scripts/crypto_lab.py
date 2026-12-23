"""Candidates C0, C1, C2 and F1 on Binance's archive, dead coins included (scripts/binance_archive.py).

Usage:  uv run python scripts/crypto_lab.py --archive DIR --etfs DIR [--json out.json]
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pandas as pd  # noqa: E402

from app.engine import portfolios as pf  # noqa: E402
from app.engine.cryptobook import book, simulate, universe  # noqa: E402
from scripts.edge_stats import bill_returns, line, parts, rule1  # noqa: E402

START = "2018-07-01"      # a year after Binance opened: the first day enough coins are 365 days old
COST = 0.002              # per side
MOM = dict(lookback=28, holdings=5, buffer=2, vol_target=0.60, vol_lookback=126)   # the app's settings, 2026-12-23


def load(root: Path, kind: str = "spot_1d") -> tuple[pd.DataFrame, pd.DataFrame]:
    """(closes, dollar volume), one column per life of a coin (LUNA, LUNA#2, …)."""
    closes, volume = {}, {}
    for p in sorted((root / kind).glob("*.parquet")):
        if not universe.is_coin(p.stem):
            continue
        df = pd.read_parquet(p)
        df.index = pd.DatetimeIndex(df.index).normalize()
        if not universe.is_coin(p.stem, df.index[0]):
            continue
        for i, part in enumerate(universe.lives(df)):
            name = p.stem if i == 0 else f"{p.stem}#{i + 1}"
            closes[name], volume[name] = part["close"], part["quote_volume"]
    days = pd.date_range(min(c.index[0] for c in closes.values()), max(c.index[-1] for c in closes.values()))
    return pd.DataFrame(closes).reindex(days), pd.DataFrame(volume).reindex(days)


def monthly(members: pd.DataFrame) -> pd.DataFrame:
    """The members chosen at a month's last close hold for the next month."""
    last = members.index.to_series().groupby(members.index.to_period("M")).max()
    return members.loc[last].reindex(members.index).ffill().fillna(False).astype(bool)


def ensemble(closes, volume, bills, slots: int, only: list[str] | None = None, cost: float = COST) -> pd.DataFrame:
    if only:
        closes, volume = closes[only], volume[only]
        members = closes.notna() & (closes.notna().cumsum() >= 365)
    else:
        members = monthly(universe.eligible(closes, volume, slots, 365, 2e6)) & closes.notna()
    used = members.columns[members.any()]
    c, m = closes[used], members[used]
    s = book.strengths(c)
    w = book.weights(s, book.vol_size(c), m, slots)
    return simulate.simulate(c.loc[START:], w.loc[START:], s.where(m, 0.0).loc[START:], cost, bills)


def momentum_audit(closes, volume, bills, top: int = 50, cost: float = COST) -> pd.Series:
    """The app's crypto momentum, choosing each week only among the coins that were big and alive that day."""
    ok = universe.eligible(closes, volume, top, 90, 0.0)
    btc, held, schedule = closes["BTC"].dropna(), [], {}
    for d in [x for x in pf.rebalance_days(closes.index, "weekly") if x >= pd.Timestamp(START)]:
        if pf.market_ok(btc, d) is False:
            schedule[d], held = {}, []
            continue
        pool = {s: closes[s].dropna() for s in ok.columns[ok.loc[d]]}
        ranked = pf.momentum_picks(pool, d, MOM["lookback"], 0, MOM["holdings"] + MOM["buffer"])
        keep = [s for s, _ in ranked if s in held][:MOM["holdings"]]
        held = keep + [s for s, _ in ranked if s not in keep][:MOM["holdings"] - len(keep)]
        k = pf.vol_scale(pool, held, d, MOM["vol_lookback"], 365, MOM["vol_target"])
        schedule[d] = {s: k / MOM["holdings"] for s in held}
    names = sorted({s for w in schedule.values() for s in w})
    target = pd.DataFrame({d: pd.Series(w, dtype=float) for d, w in schedule.items()}).T.reindex(columns=names).fillna(0.0)
    c = closes.loc[START:, names]
    target = target.reindex(c.index).ffill().fillna(0.0).where(c.notna(), 0.0)
    return simulate.simulate(c, target, target, cost, bills)["equity"].pct_change().fillna(0.0)


def carry(root: Path, coins: tuple[str, ...], bills: pd.Series, times: float = 1.0) -> pd.Series:
    """Long spot, short the perpetual while the last 7 days' funding is above 5% a year; else T-bills. Daily returns."""
    out = []
    for c in coins:
        f = pd.read_parquet(root / "funding" / f"{c}.parquet")["rate"]
        daily = f.groupby(f.index.normalize()).sum()
        spot = pd.read_parquet(root / "spot_1d" / f"{c}.parquet")["close"].pct_change()
        perp = pd.read_parquet(root / "perp_1d" / f"{c}.parquet")["close"].pct_change()
        on = (daily.rolling(7).mean() * 365 > 0.05).shift(1).fillna(False).astype(bool)
        rf = bills.reindex(daily.index).fillna(0.0)
        gain = 0.8 * (daily + (spot - perp).reindex(daily.index).fillna(0.0))
        switch = on.astype(int).diff().abs().fillna(0.0) * 0.8 * (0.001 + 0.0005) * times
        out.append(gain.where(on, rf) - switch)
    return pd.concat(out, axis=1).dropna().mean(axis=1)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--archive", type=Path, required=True)
    ap.add_argument("--etfs", type=Path, required=True)
    ap.add_argument("--json", type=Path)
    a = ap.parse_args()
    bills = bill_returns(a.etfs)
    closes, volume = load(a.archive)
    print(f"{closes.shape[1]} coin lives, {closes.index[0].date()} → {closes.index[-1].date()}; "
          f"still trading at the end: {int(closes.iloc[-1].notna().sum())}")
    btc = closes["BTC"].loc[START:].pct_change().fillna(0.0)
    runs = {"C0 app momentum": lambda k: momentum_audit(closes, volume, bills, cost=COST * k),
            "C1 ensemble, 20 coins": lambda k: ensemble(closes, volume, bills, 20, cost=COST * k)["equity"].pct_change().fillna(0.0),
            "C2 ensemble, BTC + ETH": lambda k: ensemble(closes, volume, bills, 2, ["BTC", "ETH"], COST * k)["equity"].pct_change().fillna(0.0)}
    if (a.archive / "perp_1d" / "ETH.parquet").exists():
        runs["F1 carry, BTC + ETH"] = lambda k: carry(a.archive, ("BTC", "ETH"), bills, k)
    out = {"BTC held": parts(btc, bills, 365)}
    print(line("BTC held", out["BTC held"]))
    for name, f in runs.items():
        x1, x2 = parts(f(1), bills, 365), parts(f(2), bills, 365)
        checks = rule1(x1, x2)
        out[name] = {"x1": x1, "x2": x2, "rule1": checks}
        print(line(name, x1), "\n" + line("  costs ×2", x2), f"\n  rule 1: {'PASS' if all(checks.values()) else 'fail'} {checks}", flush=True)
    if a.json:
        a.json.write_text(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
