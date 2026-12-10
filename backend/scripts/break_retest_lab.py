"""Break & retest lab: the pre-registered test of docs/superpowers/specs/2026-12-10-break-retest-design.md.

Usage:  uv run python scripts/break_retest_lab.py --bars ../data/bars [--market stocks|crypto] [--out report.md]

Long: all days, enabled only if expectancy > 0 in both periods with ≥ 100 recent cases. Short: bear days (benchmark
below SMA200), enabled only if expectancy > 0 in both periods with ≥ 100 cases overall and ≥ 30 recent. The existing
long setups, high52 and a parameter sensitivity check are reported for context only.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from strategy_lab import LONG_SETUPS, _fmt_rows, _period_rows, cutoff_for, run_lab  # noqa: E402

from app.config import get_param  # noqa: E402
from app.store import BarStore  # noqa: E402

SENSITIVITY = {"lookback 20": {"setups.break_retest.level_lookback": 20},
               "lookback 100": {"setups.break_retest.level_lookback": 100},
               "retest ≤ 10 bars": {"setups.break_retest.retest_max": 10},
               "retest ≤ 20 bars": {"setups.break_retest.retest_max": 20}}


def get(rows, variant, setup, period):
    return next(r for r in rows if r["variant"] == variant and r["setup"] == setup and r["period"] == period)


def long_passes(old: dict, new: dict) -> bool:
    return (old["expectancy"] or 0) > 0 and (new["expectancy"] or 0) > 0 and new["n"] >= 100


def short_passes(old: dict, new: dict) -> bool:
    return ((old["expectancy"] or 0) > 0 and (new["expectancy"] or 0) > 0
            and old["n"] + new["n"] >= 100 and new["n"] >= 30)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--bars", required=True)
    ap.add_argument("--market", default="stocks", choices=["stocks", "crypto"])
    ap.add_argument("--out", default=None)
    a = ap.parse_args()
    store = BarStore(Path(a.bars))
    bench = "SPY" if a.market == "stocks" else "BTC"
    from datetime import date
    cut = cutoff_for(date.today(), get_param("validation.recent_years"))
    exit_mode = get_param("plan.exit_mode", a.market)

    # long: break & retest next to the setups in use (one run; the existing ones pooled from its trades)
    rows, trades = run_lab(store, a.market, LONG_SETUPS + ["break_retest"], {"current": {}}, benchmark=bench)
    existing = [t for t in trades["current"] if t["setup"] in LONG_SETUPS]
    rows += _period_rows("current", "existing long setups pooled", existing, cut)
    lo, ln = get(rows, "current", "break_retest", "older"), get(rows, "current", "break_retest", "recent")
    long_ok = long_passes(lo, ln)

    # short: where the app would act on it (bear days), plus all days for information
    srows, _ = run_lab(store, a.market, ["break_retest_short"], {"bear days": {}}, bucket="bear", benchmark=bench)
    arows, _ = run_lab(store, a.market, ["break_retest_short"], {"all days (info)": {}}, benchmark=bench)
    so, sn = get(srows, "bear days", "break_retest_short", "older"), get(srows, "bear days", "break_retest_short", "recent")
    short_ok = short_passes(so, sn)

    # sensitivity (context only: never changes the shipped parameters)
    sens, _ = run_lab(store, a.market, ["break_retest"], SENSITIVITY, benchmark=bench)

    lines = [f"Market: **{a.market}** (benchmark {bench}) · exit mode: **{exit_mode}** · recent period from {cut}",
             f"Break & retest (long) enabled by the pre-registered rule: **{long_ok}**",
             f"Break & retest (short) enabled by the pre-registered rule: **{short_ok}**", "",
             "## Long: break & retest vs the setups in use",
             _fmt_rows(rows, ["break_retest", "existing long setups pooled", "high52", "pullback", "vcp", "momentum_burst"]), "",
             "## Short: break & retest (short)", _fmt_rows(srows + arows, ["break_retest_short"]), "",
             "## Sensitivity (context only)", _fmt_rows(sens, ["break_retest"])]
    text = "\n".join(lines)
    print(text)
    if a.out:
        Path(a.out).write_text(text + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
