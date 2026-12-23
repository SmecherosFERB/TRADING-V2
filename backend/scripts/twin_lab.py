"""Do the signals beat random entries? (round 3 of the new-edges program; the rule is in the spec)

Every trade meets 20 random twins: other stocks or coins in the list on the same day, entered at the next open (after a buy
stop: the open after its fill), with the
same stop in multiples of their own average daily range, the same exit rule and costs.

Usage:  uv run python scripts/twin_lab.py --stocks DIR --old DIR --crypto DIR --members CSV [--json out.json]
"""
from __future__ import annotations

import argparse
import json
import math
import random
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from app.config import strategy_scope  # noqa: E402
from app.engine.odds import _params, _trades, exit_kwargs, simulate_from_levels, trade_rules  # noqa: E402
from app.engine.setups.base import clean  # noqa: E402
from app.indicators import atr  # noqa: E402
from app.store import BarStore  # noqa: E402
from scripts.account_lab import CoinMembers, Members  # noqa: E402

TWINS, UNSEEN = 20, (pd.Timestamp("2008-01-01"), pd.Timestamp("2016-11-30"))
CUT = pd.Timestamp("2023-12-23")


def listed(members: Members | CoinMembers, sym: str, index: pd.DatetimeIndex) -> np.ndarray:
    if isinstance(members, CoinMembers):
        return members.table[sym].reindex(index).fillna(False).to_numpy(bool)
    return np.array([sym.split("#")[0] in members.on(d) for d in index])


def signals_of(job: tuple) -> list[dict]:
    """The setup's trades on one symbol while it was in the list."""
    folder, market, sym, setup, ok, last = job
    b = clean(BarStore(Path(folder)).load(market, sym))
    if len(b) < 220:
        return []
    trades, _ = _trades(b, setup, market, 50, b.index[-1] < last - pd.Timedelta(days=14))
    return [{"symbol": sym, "day": d, "r": t["r"], "stop": t["risk_frac"], "quality": t["quality"],
             # a buy stop fills days later, usually after a rise: its twins must not start before that fill
             "from": d if setup != "pullback" else pd.Timestamp(t["marks"][0][0] if t["marks"] else t["exit_date"])} for t in trades
            if ok[b.index.get_loc(d := pd.Timestamp(t["signal_date"]))] and t["risk_frac"]]


def twins_of(job: tuple) -> list[tuple[int, float]]:
    """(trade number, result) of the entries that fell on this symbol: [(number, day, stop distance)]."""
    folder, market, sym, setup, last, entries = job
    b = clean(BarStore(Path(folder)).load(market, sym))
    ended = b.index[-1] < last - pd.Timedelta(days=14)
    with strategy_scope(setup):
        rules, kw = trade_rules(setup, market), _params(market)
        kw.update(target_r=rules["target_r"], max_bars=rules["max_bars"])
        ex = exit_kwargs(rules["mode"], market, "long", b)
    e20, at, limit = ex.pop("ema20", None), ex.pop("atr", None), max(ex["trail_max_bars"], kw["max_bars"]) + 1
    out = []
    for number, day, stop in entries:
        j = b.index.get_loc(day)
        leg = b.iloc[j + 1:j + 1 + limit]
        if len(leg) == 0:
            continue
        r = simulate_from_levels(leg, "next_open", None, float(leg["open"].iloc[0]) * (1 - stop), **kw, **ex,
                                 ended=ended and j + 1 + limit >= len(b), ema20=None if e20 is None else e20[j + 1:],
                                 atr=None if at is None else at[j + 1:]).r
        if r is not None:
            out.append((number, r))
    return out


class Market:
    """One market's list and each member's usual daily range, day by day."""

    def __init__(self, folder: str, market: str, members: Members | CoinMembers):
        self.folder, self.market = folder, market
        store, ranges, self.ok = BarStore(Path(folder)), {}, {}
        for p in sorted((store.root / market).glob("*.parquet")):
            if market == "stocks" and p.stem in ("SPY", "QQQ"):
                continue
            b = clean(store.load(market, p.stem))
            ok = listed(members, p.stem, b.index)
            if ok.any() and len(b) >= 60:
                self.ok[p.stem] = ok
                ranges[p.stem] = (atr(b) / b["close"]).where(ok & (np.arange(len(b)) >= 60))
        self.ranges = pd.DataFrame(ranges).sort_index()
        self.last = self.ranges.index[-1]

    def test(self, setup: str, pool) -> pd.DataFrame:
        jobs = [(self.folder, self.market, s, setup, ok, self.last) for s, ok in self.ok.items()]
        rows = [r for rs in pool.map(signals_of, jobs, chunksize=8) for r in rs]
        names, table = np.array(self.ranges.columns), self.ranges.to_numpy()
        where = {d: i for i, d in enumerate(self.ranges.index)}
        entries: dict[str, list] = {}
        for n, r in enumerate(rows):
            day = table[where[r["from"]]]
            own = day[np.flatnonzero(names == r["symbol"])[0]]
            others = [k for k in np.flatnonzero(day > 0) if names[k] != r["symbol"]]
            if not own > 0 or len(others) < TWINS:
                continue
            for k in random.Random(f"{r['symbol']}|{setup}|{r['day'].date()}").sample(others, TWINS):
                entries.setdefault(str(names[k]), []).append((n, r["from"], min(0.9, r["stop"] * float(day[k]) / float(own))))
        got: dict[int, list[float]] = {}
        jobs = [(self.folder, self.market, s, setup, self.last, e) for s, e in entries.items()]
        for n, r in (x for xs in pool.map(twins_of, jobs, chunksize=8) for x in xs):
            got.setdefault(n, []).append(r)
        return pd.DataFrame([{**rows[n], "twin": float(np.mean(v))} for n, v in got.items()])


def weekly_t(d: pd.DataFrame) -> tuple[float, int]:
    """t of (trade − twins) with every calendar week as one observation."""
    w = (d["r"] - d["twin"]).groupby(d["day"].dt.to_period("W")).mean()
    return (float(w.mean() / (w.std() / math.sqrt(len(w)))), len(w)) if len(w) > 2 else (0.0, len(w))


def show(name: str, d: pd.DataFrame) -> dict:
    t, weeks = weekly_t(d)
    out = {"n": len(d), "r": float(d["r"].mean()), "twin": float(d["twin"].mean()), "t": t, "weeks": weeks}
    print(f"  {name:24s} {out['n']:6d} trades  signal {out['r']:+.3f} R   random twins {out['twin']:+.3f} R   difference "
          f"{out['r'] - out['twin']:+.3f}  t {t:5.2f} ({weeks} weeks)", flush=True)
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    for x in ("stocks", "old", "crypto", "members"):
        ap.add_argument(f"--{x}", required=True)
    ap.add_argument("--json", type=Path)
    ap.add_argument("--rows", type=Path, help="every trade with its twins' average, for closer looks")
    a = ap.parse_args()
    members, res, rows = Members(Path(a.members)), {}, {}
    before, since = Market(a.old, "stocks", members), Market(a.stocks, "stocks", members)
    coins = Market(a.crypto, "crypto", CoinMembers(BarStore(Path(a.crypto))))
    with ProcessPoolExecutor(4) as pool:
        for setup in ("pullback", "momentum_burst"):
            print(f"stocks {setup}")
            old = before.test(setup, pool)
            old = old[(old["day"] >= UNSEEN[0]) & (old["day"] <= UNSEEN[1])]
            new = since.test(setup, pool)
            rows[f"stocks {setup}"] = pd.concat([old, new])
            unseen, seen, whole = show("unseen 2008 → 2016-11", old), show("2016-12 → 2026", new), show("all", pd.concat([old, new]))
            show("  of which recent", new[new["day"] >= CUT])
            keep = whole["t"] >= 2 and whole["r"] > whole["twin"] and unseen["r"] > 0
            res[f"stocks {setup}"] = {"unseen": unseen, "seen": seen, "all": whole, "keep": keep}
            print("  →", "KEEP" if keep else "SWITCH OFF")
        for setup in ("high52", "momentum_burst"):
            print(f"crypto {setup}")
            d = rows[f"crypto {setup}"] = coins.test(setup, pool)
            whole = show("all", d)
            show("  of which recent", d[d["day"] >= CUT])
            res[f"crypto {setup}"] = {"all": whole, "keep": whole["t"] >= 2 and whole["r"] > whole["twin"]}
            print("  →", "KEEP" if res[f"crypto {setup}"]["keep"] else "SWITCH OFF")
    if a.rows:
        pd.to_pickle(rows, a.rows)
    if a.json:
        a.json.write_text(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
