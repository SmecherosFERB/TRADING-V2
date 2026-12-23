"""Round 6 of the new-edges program: every candidate that was good before 2023-12-23, held together (rules in the spec).

Usage:  uv run python scripts/bundle_lab.py --prices DIR --vix DIR --archive DIR --bars DIR --unseen DIR \
        --stocks DIR --crypto DIR --etfs DIR --members CSV [--json OUT]
"""
from __future__ import annotations

import argparse
import json
import sys
from dataclasses import replace
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from app.config import set_overrides  # noqa: E402
from app.engine.trial.flows import month_place  # noqa: E402
from scripts import crypto_lab, flow_lab, intraday_lab  # noqa: E402
from scripts.account_lab import Data, costs, hold, world  # noqa: E402
from scripts.edge_stats import CUT, bill_returns, line, parts  # noqa: E402
from scripts.intraday_checks import RENAMED  # noqa: E402

LOOKBACK, MOVE, SHARES = 126, 0.0002, (0.2, 0.4)


def bundle(members: pd.DataFrame, cost: float) -> tuple[pd.Series, pd.DataFrame]:
    """Daily returns of the members held together, each at 1 ÷ its past volatility, chosen at each month's first close."""
    vol = members.rolling(LOOKBACK).std()
    inv = (1 / vol).where(members.notna() & (vol > 0))
    want = inv.div(inv.sum(axis=1), axis=0).fillna(0.0)
    first = month_place(members.index)[1] == 1
    r = members.fillna(0.0).to_numpy()
    w, out, held = np.zeros(members.shape[1]), [], []
    for i in range(len(members)):
        held.append(w.copy())
        gain = float(w @ r[i])
        w = w * (1 + r[i]) / (1 + gain) if w.any() else w
        fee = 0.0
        if first.iloc[i]:
            new = want.iloc[i].to_numpy()
            fee, w = np.abs(new - w).sum() * cost, new
        out.append((1 + gain) * (1 - fee) - 1)
    return pd.Series(out, members.index), pd.DataFrame(held, members.index, members.columns)


def lead(new: pd.Series, base: pd.Series, bills: pd.Series, runs: int = 2000, block: int = 21, seed: int = 7) -> float:
    """How often the new account has the higher Sharpe when the days are redrawn in blocks of a month."""
    a, b = (new - bills).to_numpy(), (base - bills).to_numpy()
    rng, n, wins = np.random.default_rng(seed), len(a), 0
    for _ in range(runs):
        pick = ((rng.integers(0, n, n // block + 1)[:, None] + np.arange(block)) % n).ravel()[:n]
        x, y = a[pick], b[pick]
        wins += x.mean() / x.std() > y.mean() / y.std()
    return wins / runs


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    for x in ("prices", "vix", "archive", "bars", "unseen", "stocks", "crypto", "etfs", "members"):
        ap.add_argument(f"--{x}", type=Path, required=True)
    ap.add_argument("--json", type=Path)
    a = ap.parse_args()
    fw = flow_lab.World(a.prices, a.vix)
    closes, volume = crypto_lab.load(a.archive)
    old, new = intraday_lab.load(a.unseen, "QQQQ"), intraday_lab.load(a.bars, "QQQ")
    daily, out, checks = bill_returns(a.etfs), {}, {s: [] for s in SHARES}
    for k in (1, 2):
        c2 = crypto_lab.ensemble(closes, volume, daily, 2, ["BTC", "ETH"], crypto_lab.COST * k)["equity"]
        early = intraday_lab.backtest(old, 1.0, intraday_lab.COST * k)["ret"]
        i2 = pd.concat([early[early.index < RENAMED], intraday_lab.backtest(new, 1.0, intraday_lab.COST * k)["ret"]])
        i2 = i2[~i2.index.duplicated(keep="last")]
        end = i2.index[-1]
        days = fw.index[(fw.index >= "2002-08-01") & (fw.index <= end)]
        bills = fw.bills.reindex(days)
        c2 = c2.reindex(days).pct_change(fill_method=None)
        members = pd.DataFrame({"C2": c2, "I2": i2.reindex(days) + bills, "M1": flow_lab.m1(fw, k).reindex(days),
                                "V1": flow_lab.v1(fw, k).reindex(days)})
        ret, held = bundle(members, MOVE * k)
        set_overrides({**costs(k), "strategies.core_book.capital_pct": 90})
        base_world = world(Data(*(str(getattr(a, x)) for x in ("stocks", "crypto", "etfs", "members"))), [])
        idx = base_world.index[base_world.index <= end]
        base = base_world.replay(0)["equity"].reindex(idx).pct_change().dropna()
        rf = fw.bills.reindex(base.index)
        rows = {"account": base, "SPY": hold(base_world.spy, idx).pct_change().dropna(), "bundle alone": ret.reindex(base.index),
                **{f"  {c}": members[c].reindex(base.index).fillna(rf) for c in members}}
        for s in SHARES:
            set_overrides({**costs(k), "strategies.core_book.capital_pct": 90 - round(100 * s)})
            w = world(Data(*(str(getattr(a, x)) for x in ("stocks", "crypto", "etfs", "members"))), [])
            w = replace(w, parts={**w.parts, "bundle": (ret.reindex(w.index).fillna(0.0), s)}, index=w.index[w.index <= end])
            rows[f"B{round(100 * s)}"] = w.replay(0)["equity"].pct_change().dropna().reindex(base.index)
        print(f"\ncosts ×{k}, {base.index[0].date()} → {base.index[-1].date()}")
        res = {n: parts(r, rf, 252) for n, r in rows.items()}
        for n, p in res.items():
            print(line(n, p))
        long = ret["2007-06":]
        print("shares in the last month", held.iloc[-1].round(3).to_dict(), "volatility a year", (members[-126:].std() * 252 ** 0.5).round(3).to_dict())
        print(line("bundle since 2007", parts(long, fw.bills, 252)))
        if k == 1:
            print("average shares", held.reindex(base.index).mean().round(2).to_dict(), "\ncorrelations (excess)\n",
                  pd.DataFrame({n: rows[n] - rf for n in ("account", "SPY", "bundle alone", "  C2", "  I2", "  M1", "  V1")}).corr().round(2).to_string())
        for s in SHARES:
            n = f"B{round(100 * s)}"
            p, q = res[n], res["account"]
            won = lead(rows[n], base, rf)
            c = {"older": p["older"]["sharpe"] > q["older"]["sharpe"], "recent": p["recent"]["sharpe"] > q["recent"]["sharpe"],
                 "drop": p["all"]["dd"] >= q["all"]["dd"] - 0.01, "bootstrap ≥ 90%": won >= 0.9}
            checks[s].append(all(c.values()))
            print(f"  {n} ×{k}: bootstrap {won:.0%} {'pass' if all(c.values()) else 'FAIL'} {[x for x, v in c.items() if not v]}")
        out[f"x{k}"] = res
    for s in SHARES:
        print(f"B{round(100 * s)}:", "PASS" if all(checks[s]) else "fail")
    print("recent starts", CUT.date())
    if a.json:
        a.json.write_text(json.dumps(out, indent=1, default=float))


if __name__ == "__main__":
    main()
