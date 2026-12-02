"""Replay the pullback setup over a bar cache with optional rules switched on, one variant at a time.

Usage:  uv run python scripts/compare_rules.py --bars ../data/bars [--market stocks] [--years 10]
Prints cases, win rate (95% Wilson range), expectancy (95% range) and buy stops that never triggered per
variant. Same simulation as the app's universe odds (non-overlapping trades, costs, 2R target, time stop).
"baseline" is the yaml defaults, or your saved Admin settings with --db ../data/trading.db.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app import db  # noqa: E402
from app.config import get_overrides, get_param, set_overrides  # noqa: E402
from app.engine.insights import expectancy_ci, wilson  # noqa: E402
from app.engine.odds import _trades  # noqa: E402
from app.store import BarStore  # noqa: E402

DEFAULT_VARIANTS: dict[str, dict] = {
    "baseline": {},
    "depth20": {"setups.pullback.max_depth_pct": 0.20},
    "depth2.5atr": {"setups.pullback.max_depth_atr": 2.5},
    "sma20": {"setups.pullback.require_close_above_sma20": True},
    "depth20+sma20": {"setups.pullback.max_depth_pct": 0.20, "setups.pullback.require_close_above_sma20": True},
}


def load_saved_overrides(db_path: Path) -> None:
    """Use the settings saved in the app's database (Admin → Settings) as the baseline."""
    conn = db.connect(Path(db_path))
    try:
        set_overrides(db.get_overrides(conn))
    finally:
        conn.close()


def _symbols(store: BarStore, market: str) -> list[str]:
    d = store.root / market
    return sorted(p.stem for p in d.glob("*.parquet")) if d.exists() else []


def run(store: BarStore, market: str, variants: dict[str, dict], setup: str = "pullback",
        years: int | None = None) -> list[dict]:
    base = get_overrides()
    years = years or get_param("odds.max_years")
    bars = {s: store.load(market, s) for s in _symbols(store, market)}
    bars = {s: b for s, b in bars.items() if b is not None and len(b) >= 220}
    rows = []
    try:
        for name, ov in variants.items():
            set_overrides({**base, **ov})
            rs: list[float] = []
            nt = 0
            for b in bars.values():
                trades, not_triggered = _trades(b, setup, market, years)
                rs += [t["r"] for t in trades]
                nt += len(not_triggered)
            n = len(rs)
            wins = sum(1 for r in rs if r > 0)
            rows.append({"variant": name, "n": n, "win_rate": wins / n if n else None, "win_ci": wilson(wins, n),
                         "expectancy": sum(rs) / n if n else None, "expectancy_ci": expectancy_ci(rs),
                         "not_triggered": nt, "symbols": len(bars)})
    finally:
        set_overrides(base)
    return rows


def _fmt(rows: list[dict]) -> str:
    out = ["| Variant | Cases | Win rate (95% range) | Expectancy (95% range) | Not triggered |",
           "|---|---:|---|---|---:|"]
    for r in rows:
        wr = (f"{r['win_rate'] * 100:.1f}% ({r['win_ci'][0] * 100:.0f}–{r['win_ci'][1] * 100:.0f}%)"
              if r["win_rate"] is not None and r["win_ci"] else "n/a")
        ex = (f"{r['expectancy']:+.3f}R" + (f" ({r['expectancy_ci'][0]:+.3f}…{r['expectancy_ci'][1]:+.3f})"
                                             if r["expectancy_ci"] else "")) if r["expectancy"] is not None else "n/a"
        out.append(f"| {r['variant']} | {r['n']} | {wr} | {ex} | {r['not_triggered']} |")
    return "\n".join(out)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--bars", required=True, help="bar cache root (contains stocks/ and crypto/)")
    ap.add_argument("--market", default="stocks", choices=["stocks", "crypto"])
    ap.add_argument("--years", type=int, default=None)
    ap.add_argument("--db", default=None, help="app database whose saved settings become the baseline")
    a = ap.parse_args()
    if a.db:
        load_saved_overrides(Path(a.db))
    rows = run(BarStore(Path(a.bars)), a.market, DEFAULT_VARIANTS, years=a.years)
    print(f"{rows[0]['symbols'] if rows else 0} symbols, market {a.market}\n")
    print(_fmt(rows))


if __name__ == "__main__":
    main()
