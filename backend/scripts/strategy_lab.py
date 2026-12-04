"""Strategy lab: replay every setup per variant and judge it on older years vs the last N years.

Usage:  uv run python scripts/strategy_lab.py --bars ../data/bars [--market stocks] [--out report.md]

Variants (exit modes, odds shrinkage, market-state gate) are adopted only by the pre-registered rule in the
design (docs/superpowers/specs/2026-12-04-strategy-lab-shorts-gap-design.md): better expectancy than the baseline
in BOTH periods and a recent total R that is not lower; shrinkage by the lowest recent Brier score.
"""
from __future__ import annotations

import argparse
import sys
from collections import defaultdict
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app import config  # noqa: E402
from app.config import get_overrides, get_param, set_overrides  # noqa: E402
from app.engine.insights import expectancy_ci, wilson  # noqa: E402
from app.engine.odds import setup_stats  # noqa: E402
from app.engine.validation import brier, predict_walk_forward  # noqa: E402
from app.store import BarStore  # noqa: E402

EXIT_VARIANTS = {"fixed": {}, "partial_trail": {"plan.exit_mode": "partial_trail"},
                 "trail_ema20": {"plan.exit_mode": "trail_ema20"}, "chandelier": {"plan.exit_mode": "chandelier"}}
LONG_SETUPS = ["vcp", "momentum_burst", "pullback", "high52"]
SHRINK_KS = [0, 10, 20, 40]


def market_overrides(ov: dict, market: str) -> dict:
    """For crypto, a variant setting that crypto_overrides already sets must override that crypto value instead."""
    if market != "crypto":
        return dict(ov)
    co = config.load_defaults().get("crypto_overrides", {})
    return {(f"crypto_overrides.{k}" if config._lookup(co, k) is not config._MISSING else k): v for k, v in ov.items()}


def _symbols(store: BarStore, market: str, benchmark: str) -> list[str]:
    d = store.root / market
    return sorted(p.stem for p in d.glob("*.parquet") if p.stem not in (benchmark, "QQQ")) if d.exists() else []


def cutoff_for(today: date, recent_years: int) -> date:
    return date(today.year - recent_years, today.month, min(today.day, 28))


def metrics(trades: list[dict]) -> dict:
    rs = [t["r"] for t in sorted(trades, key=lambda t: t["exit_date"])]
    n = len(rs)
    wins = sum(1 for r in rs if r > 0)
    cum = peak = dd = 0.0
    for r in rs:
        cum += r
        peak = max(peak, cum)
        dd = min(dd, cum - peak)
    gains, losses = sum(r for r in rs if r > 0), -sum(r for r in rs if r < 0)
    return {"n": n, "win_rate": wins / n if n else None, "win_ci": wilson(wins, n),
            "expectancy": sum(rs) / n if n else None, "expectancy_ci": expectancy_ci(rs),
            "total_r": round(sum(rs), 2), "max_dd_r": round(dd, 2),
            "profit_factor": round(gains / losses, 3) if losses else None}


def gate_filter(trades: list[dict]) -> list[dict]:
    """Keep only trades the market-state gate would allow: drop a trade when the trades of the same market state that
    had already exited (≥ odds.min_setup_cases of them) lost money on average. Trades without a state are kept."""
    need = get_param("odds.min_setup_cases")
    kept = []
    by_bucket: dict[tuple, list[dict]] = defaultdict(list)  # per setup and market state, like the live gate
    for t in trades:
        if t.get("bucket"):
            by_bucket[(t.get("setup"), t["bucket"])].append(t)
    for t in trades:
        b = t.get("bucket")
        if not b:
            kept.append(t)
            continue
        prior = [x["r"] for x in by_bucket[(t.get("setup"), b)] if x["exit_date"] < t["signal_date"]]
        if len(prior) >= need and sum(prior) / len(prior) <= 0:
            continue
        kept.append(t)
    return kept


def run_lab(store: BarStore, market: str, setups: list[str], variants: dict[str, dict], recent_years: int = 3,
            bucket: str | None = None, today: date | None = None, benchmark: str = "SPY"
            ) -> tuple[list[dict], dict[str, list[dict]]]:
    """Rows of metrics per variant × setup (and "ALL" pooled) × period, plus the raw trades per variant
    (each trade carries its setup and market-state bucket). `bucket` restricts to one market state."""
    base = get_overrides()
    today = today or date.today()
    cut = cutoff_for(today, recent_years)
    histories = [(s, store.load(market, s)) for s in _symbols(store, market, benchmark)]
    histories = [(s, b) for s, b in histories if b is not None and len(b) >= 220]
    bench = store.load(market, benchmark)
    rows: list[dict] = []
    all_trades: dict[str, list[dict]] = {}
    try:
        for name, ov in variants.items():
            set_overrides({**base, **market_overrides(ov, market)})
            pooled: list[dict] = []
            for setup in setups:
                collected: list[dict] = []
                setup_stats(histories, setup, market, bench, collect=collected)
                ts = [{**t, "setup": setup} for t in collected if bucket is None or t["bucket"] == bucket]
                pooled += ts
                rows += _period_rows(name, setup, ts, cut)
            rows += _period_rows(name, "ALL", pooled, cut)
            all_trades[name] = pooled
    finally:
        set_overrides(base)
    return rows, all_trades


def _period_rows(variant: str, setup: str, trades: list[dict], cut: date) -> list[dict]:
    older = [t for t in trades if t["signal_date"] < cut]
    recent = [t for t in trades if t["signal_date"] >= cut]
    return [{"variant": variant, "setup": setup, "period": p, **metrics(ts)}
            for p, ts in (("older", older), ("recent", recent))]


def adopt(rows: list[dict], baseline: str, candidates: list[str]) -> str:
    """Pre-registered rule: a candidate beats the baseline only with higher expectancy in both periods and a recent
    total R that is not lower; several pass → the highest recent expectancy. Otherwise the baseline stays."""
    get = {(r["variant"], r["period"]): r for r in rows if r["setup"] == "ALL"}
    b_old, b_new = get[(baseline, "older")], get[(baseline, "recent")]
    passed = []
    for c in candidates:
        o, n = get.get((c, "older")), get.get((c, "recent"))
        if not o or not n or o["expectancy"] is None or n["expectancy"] is None:
            continue
        if (o["expectancy"] > b_old["expectancy"] and n["expectancy"] > b_new["expectancy"]
                and n["total_r"] >= b_new["total_r"]):
            passed.append((n["expectancy"], c))
    return max(passed)[1] if passed else baseline


def brier_by_k(trades: list[dict], ks: list[int], cut: date) -> dict[int, dict[str, float | None]]:
    """Calibration error of the walk-forward win-rate prediction for each shrinkage k (per setup, pooled)."""
    out = {}
    by_setup: dict[str, list[dict]] = defaultdict(list)
    for t in trades:
        by_setup[t["setup"]].append(t)
    for k in ks:
        older, recent = [], []
        for ts in by_setup.values():
            ts = sorted(ts, key=lambda t: t["signal_date"])
            for p, t in zip(predict_walk_forward(ts, k), ts, strict=True):
                if p is not None:
                    (older if t["signal_date"] < cut else recent).append((p, t["r"] > 0))
        out[k] = {"older": brier(older), "recent": brier(recent), "n_recent": len(recent)}
    return out


def _fmt_rows(rows: list[dict], setups: list[str]) -> str:
    out = ["| Variant | Setup | Period | Cases | Win rate (95%) | Expectancy (95%) | Total R | Max DD (R) | Profit factor |",
           "|---|---|---|---:|---|---|---:|---:|---:|"]
    for r in rows:
        if r["setup"] not in setups:
            continue
        wr = f"{r['win_rate'] * 100:.1f}% ({r['win_ci'][0] * 100:.0f}–{r['win_ci'][1] * 100:.0f}%)" if r["win_rate"] is not None and r["win_ci"] else "n/a"
        ex = (f"{r['expectancy']:+.3f}R" + (f" ({r['expectancy_ci'][0]:+.2f}…{r['expectancy_ci'][1]:+.2f})" if r["expectancy_ci"] else "")
              if r["expectancy"] is not None else "n/a")
        pf = f"{r['profit_factor']:.2f}" if r["profit_factor"] else "n/a"
        out.append(f"| {r['variant']} | {r['setup']} | {r['period']} | {r['n']} | {wr} | {ex} | {r['total_r']:+.1f} | {r['max_dd_r']:.1f} | {pf} |")
    return "\n".join(out)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--bars", required=True)
    ap.add_argument("--market", default="stocks", choices=["stocks", "crypto"])
    ap.add_argument("--out", default=None)
    a = ap.parse_args()
    store = BarStore(Path(a.bars))
    today = date.today()
    cut = cutoff_for(today, get_param("validation.recent_years"))
    bench = "SPY" if a.market == "stocks" else "BTC"
    variants = {name: {"plan.exit_mode": name} for name in EXIT_VARIANTS}
    rows, trades = run_lab(store, a.market, LONG_SETUPS, variants, today=today, benchmark=bench)
    current = get_param("plan.exit_mode", a.market)  # the baseline is whatever this market uses today
    mode = adopt(rows, current, [v for v in variants if v != current])
    base_trades = trades[mode]
    gated = gate_filter(sorted(base_trades, key=lambda t: t["signal_date"]))
    gate_rows = _period_rows(f"{mode}+gate", "ALL", gated, cut) + [r for r in rows if r["variant"] == mode and r["setup"] == "ALL"]
    gate_on = adopt([{**r, "variant": "base" if r["variant"] == mode else r["variant"]} for r in gate_rows],
                    "base", [f"{mode}+gate"]) != "base"
    briers = brier_by_k(base_trades, SHRINK_KS, cut)
    best_k = min((k for k in SHRINK_KS if briers[k]["recent"] is not None), key=lambda k: briers[k]["recent"])
    lines = [f"Market: **{a.market}** (benchmark {bench}) · exit mode in use before this run: **{current}**",
             f"Exit mode adopted: **{mode}**", f"Market-state gate adopted: **{gate_on}**",
             f"Shrinkage k adopted: **{best_k}**", "", "## All long setups pooled", _fmt_rows(rows, ["ALL"]), "",
             "## Market-state gate (under the adopted exit mode)", _fmt_rows(gate_rows, ["ALL"]), "",
             "## Odds shrinkage — calibration error (Brier, lower is better)", "| k | Older | Recent | Recent predictions |",
             "|---:|---:|---:|---:|"]
    lines += [f"| {k} | {v['older']:.4f} | {v['recent']:.4f} | {v['n_recent']} |" for k, v in briers.items()
              if v["older"] is not None and v["recent"] is not None]
    lines += ["", "## Per setup", _fmt_rows(rows, LONG_SETUPS)]
    text = "\n".join(lines)
    print(text)
    if a.out:
        Path(a.out).write_text(text + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
