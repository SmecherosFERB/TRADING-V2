"""Compare whole-account variants without the luck of signal order (design 2026-12-23-core-book, amendment).

Most signals are skipped for lack of cash, so one run of the account test depends on which same-day signals come
first. Here every variant meets the same N random orders, and medians and paired wins are compared.

Usage:  uv run python scripts/variant_lab.py --stocks DIR --crypto DIR --etfs DIR --members CSV --orders 40
            --variant "B:account.rebalance_band_pct=20,strategies.momentum_portfolio.crypto.hold_buffer=2"
            --variant "V1:core=30,strategies.momentum_burst.markets.stocks=false" [--json out.json]
The baseline is the app as configured. `core=N`: the Core book replaces the multi-asset trend at N % of the account.
"""
from __future__ import annotations

import argparse
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from statistics import median

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pandas as pd  # noqa: E402
import yaml  # noqa: E402

from app.config import get_param, set_overrides  # noqa: E402
from app.engine import perfstats as ps  # noqa: E402
from app.engine.account_sim import simulate_account  # noqa: E402
from app.store import BarStore  # noqa: E402
from scripts.account_lab import (  # noqa: E402
    TEST_START,
    Members,
    core_book,
    equity_on,
    signal_trades,
    sleeves,
    spy_close,
)
from scripts.strategy_lab import cutoff_for  # noqa: E402

PERIODS = ("older", "recent")
WIN_SHARE, EXTRA_DD = 0.60, 0.01


@dataclass(frozen=True)
class Variant:
    name: str
    core: float = 0.0
    settings: dict = field(default_factory=dict)

    @classmethod
    def parse(cls, text: str) -> Variant:
        name, _, rest = text.partition(":")
        pairs = {k: yaml.safe_load(v) for k, v in (x.split("=", 1) for x in rest.split(",") if x)}
        return cls(name, float(pairs.pop("core", 0)), pairs)


@dataclass(frozen=True)
class Data:
    stocks: str
    crypto: str
    etfs: str
    members: str


def costs(times: float) -> dict:
    return {"costs.stocks": 0.001 * times, "costs.crypto": 0.002 * times}


def trades_at(job: tuple[Data, float]) -> list[dict]:
    """The configured strategies' trades (the slow part); variants only filter them."""
    d, times = job
    set_overrides(costs(times))
    return signal_trades(BarStore(Path(d.stocks)), BarStore(Path(d.crypto)), Members(Path(d.members)), date.today())


def run_variant(job: tuple[Data, float, Variant, list[dict], int]) -> list[dict]:
    d, times, v, trades, orders = job
    set_overrides({**costs(times), **v.settings})
    stocks, crypto, etfs = (BarStore(Path(p)) for p in (d.stocks, d.crypto, d.etfs))
    sl, start = sleeves(stocks, crypto, etfs, Members(Path(d.members)))
    if v.core:
        sl.pop("Multi-asset trend", None)
        sl["Core book"] = (core_book(etfs, crypto), v.core / 100)
    spy = spy_close(etfs, stocks)
    start = max(start, pd.Timestamp(TEST_START))
    end = min(min(eq.index[-1] for eq, _ in sl.values()), spy.index[-1])
    index = spy.index[(spy.index >= start) & (spy.index <= end)]
    parts = {k: (equity_on(eq, index).pct_change().fillna(0.0), w) for k, (eq, w) in sl.items()}
    mine = [t for t in trades if pd.Timestamp(t["signal_date"]) >= start
            and get_param(f"strategies.{t['setup']}.markets.{t['market']}")]
    cut = pd.Timestamp(cutoff_for(date.today(), int(get_param("validation.recent_years"))))
    risk = get_param("strategies.pullback.risk")
    out = []
    for seed in range(orders):
        eq = simulate_account(parts, mine, index, risk_pct=risk["per_trade_pct"] / 100, max_positions=risk["max_positions"],
                              max_open_risk_pct=risk["max_open_risk_pct"] / 100, seed=seed,
                              max_position_pct=float(get_param("plan.max_position_pct")) / 100,
                              cash_check=bool(get_param("account.cash_check")))["equity"]
        full = ps.stats(eq)
        out.append({"older": ps.stats(eq[eq.index < cut])["sharpe"], "recent": ps.stats(eq[eq.index >= cut])["sharpe"],
                    "all": full["sharpe"], "cagr": full["cagr"], "dd": full["max_drawdown"],
                    "recent_cagr": ps.stats(eq[eq.index >= cut])["cagr"]})
    return out


def mid(runs: list[dict], key: str) -> float:
    return median(r[key] for r in runs)


def verdict(base: dict[float, list[dict]], var: dict[float, list[dict]]) -> tuple[bool, dict]:
    """The amended rule: median Sharpe higher and 60% paired wins in all four cells, worst drop ≤ 1 point deeper."""
    wins = {(k, p): sum(v[p] > b[p] for v, b in zip(var[k], base[k], strict=True)) / len(var[k]) for k in var for p in PERIODS}
    ok = all(mid(var[k], p) > mid(base[k], p) and wins[k, p] >= WIN_SHARE for k in var for p in PERIODS)
    return ok and all(mid(var[k], "dd") >= mid(base[k], "dd") - EXTRA_DD for k in var), wins


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    for x in ("stocks", "crypto", "etfs", "members"):
        ap.add_argument(f"--{x}", required=True)
    ap.add_argument("--variant", action="append", default=[], type=Variant.parse)
    ap.add_argument("--orders", type=int, default=40)
    ap.add_argument("--cache", type=Path, help="keep the trades here between calls")
    ap.add_argument("--json", type=Path)
    a = ap.parse_args()
    d = Data(a.stocks, a.crypto, a.etfs, a.members)
    levels, variants = (1.0, 2.0), [Variant("as configured"), *a.variant]
    with ProcessPoolExecutor(4) as pool:
        if a.cache and a.cache.exists():
            trades = pd.read_pickle(a.cache)
        else:
            trades = dict(zip(levels, pool.map(trades_at, [(d, k) for k in levels]), strict=True))
            if a.cache:
                pd.to_pickle(trades, a.cache)
        jobs = [(d, k, v, trades[k], a.orders) for v in variants for k in levels]
        done = dict(zip([(j[2].name, j[1]) for j in jobs], pool.map(run_variant, jobs), strict=True))
    res = {v.name: {k: done[v.name, k] for k in levels} for v in variants}
    base = res["as configured"]
    summary = {}
    for name, runs in res.items():
        ok, wins = (None, {}) if name == "as configured" else verdict(base, runs)
        summary[name] = {"adopt": ok, "wins": {f"x{k:g} {p}": round(w, 2) for (k, p), w in wins.items()}}
        for k in levels:
            m = {key: mid(runs[k], key) for key in ("older", "recent", "all", "cagr", "recent_cagr", "dd")}
            lo, hi = min(r["recent"] for r in runs[k]), max(r["recent"] for r in runs[k])
            summary[name][f"x{k:g}"] = {x: round(y, 4) for x, y in m.items()}
            print(f"{name:14s} x{k:g} older {m['older']:.3f} recent {m['recent']:.3f} [{lo:.2f}..{hi:.2f}] all {m['all']:.3f} "
                  f"{m['cagr'] * 100:+.1f}%/yr (recent {m['recent_cagr'] * 100:+.1f}%) dd {m['dd'] * 100:.1f}%")
        if ok is not None:
            print(f"{'':14s} → {'ADOPT' if ok else 'reject'} · paired wins {summary[name]['wins']}")
    if a.json:
        a.json.write_text(json.dumps({"orders": a.orders, "variants": summary}, indent=1))


if __name__ == "__main__":
    main()
