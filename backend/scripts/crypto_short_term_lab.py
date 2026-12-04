"""Crypto short-term lab: the oversold bounce (long, counter-trend) and the two shorts with a short-term exit.

Usage:  uv run python scripts/crypto_short_term_lab.py --bars ../data/bars [--out report.md]

Rules fixed before the run (docs/superpowers/specs/2026-12-04-crypto-short-term-design.md):
- oversold_bounce on: expectancy > 0 in both periods, ≥ 100 cases, ≥ 30 recent, and expectancy > 0 in the bear
  sample (BTC below its 200-day average) with ≥ 30 cases there.
- each short on: in the bear sample, expectancy > 0 in both periods, ≥ 100 cases, ≥ 30 recent.
"""
from __future__ import annotations

import argparse
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pandas as pd  # noqa: E402

from app.config import get_param  # noqa: E402
from app.engine.odds import trade_rules  # noqa: E402
from app.store import BarStore  # noqa: E402
from scripts.strategy_lab import cutoff_for, metrics, run_lab  # noqa: E402

LONGS = ["oversold_bounce"]
SHORTS = ["breakdown", "failed_rally"]


def split(trades: list[dict], cut: date) -> dict[str, dict]:
    older = [t for t in trades if t["signal_date"] < cut]
    recent = [t for t in trades if t["signal_date"] >= cut]
    return {"all": metrics(trades), "older": metrics(older), "recent": metrics(recent)}


def decide_long(all_m: dict, bear_m: dict) -> bool:
    o, r, a = all_m["older"], all_m["recent"], all_m["all"]
    return bool(o["n"] and r["n"] and o["expectancy"] > 0 and r["expectancy"] > 0 and a["n"] >= 100 and r["n"] >= 30
                and bear_m["all"]["n"] >= 30 and bear_m["all"]["expectancy"] > 0)


def decide_short(bear_m: dict) -> bool:
    o, r, a = bear_m["older"], bear_m["recent"], bear_m["all"]
    return bool(o["n"] and r["n"] and o["expectancy"] > 0 and r["expectancy"] > 0 and a["n"] >= 100 and r["n"] >= 30)


def evaluate(store: BarStore, today: date) -> dict:
    cut = cutoff_for(today, get_param("validation.recent_years"))
    _rows, trades = run_lab(store, "crypto", LONGS + SHORTS, {"live": {}}, today=today, benchmark="BTC")
    out = {}
    for name in LONGS + SHORTS:
        ts = [t for t in trades["live"] if t["setup"] == name]
        bear = [t for t in ts if t.get("bucket") == "bear"]
        all_m, bear_m = split(ts, cut), split(bear, cut)
        on = decide_long(all_m, bear_m) if name in LONGS else decide_short(bear_m)
        out[name] = {"all": all_m, "bear": bear_m, "enable": on, "rules": trade_rules(name, "crypto")}
    return out


def _fmt(m: dict) -> str:
    if not m["n"]:
        return "0 cases"
    ci = m["expectancy_ci"]
    return (f"{m['n']} cases · win {m['win_rate'] * 100:.0f}% · {m['expectancy']:+.3f}R"
            + (f" ({ci[0]:+.2f}…{ci[1]:+.2f})" if ci else "") + f" · total {m['total_r']:+.1f}R")


def render(res: dict) -> str:
    lines = ["# Crypto short-term lab", ""]
    for name, r in res.items():
        ru = r["rules"]
        lines += [f"## {name} — exit {ru['mode']}, target {ru['target_r']}R, max {ru['max_bars']} bars → "
                  f"**{'ENABLE' if r['enable'] else 'stay off'}**", "",
                  "| Sample | Period | Result |", "|---|---|---|"]
        for sample in ("all", "bear"):
            for period in ("older", "recent", "all"):
                lines.append(f"| {'All days' if sample == 'all' else 'Bear (BTC < 200-day avg)'} | {period} | "
                             f"{_fmt(r[sample][period])} |")
        lines.append("")
    return "\n".join(lines)


def regime_block_test(store: BarStore, today: date) -> dict:
    """Addendum: enabled long setups on days the regime would block (BTC trend score < 40) vs the other days."""
    from scripts.score_lab import ENTRIES_MIN, _trend_series

    cut = cutoff_for(today, get_param("validation.recent_years"))
    longs = [n for n, on in get_param("setups.enabled", "crypto").items() if on and n in ("vcp", "momentum_burst",
                                                                                      "pullback", "high52")]
    _rows, trades = run_lab(store, "crypto", longs, {"live": {}}, today=today, benchmark="BTC")
    trend = _trend_series(store.load("crypto", "BTC"))
    def blocked(t):
        v = trend.asof(pd.Timestamp(t["signal_date"])) if trend is not None else None
        return v is not None and v == v and v < ENTRIES_MIN

    ts = trades["live"]
    b = split([t for t in ts if blocked(t)], cut)
    ok = split([t for t in ts if not blocked(t)], cut)
    allow = decide_short(b)  # same shape: > 0 in both periods, ≥ 100 cases, ≥ 30 recent
    return {"blocked": b, "allowed": ok, "allow_in_risk_off": allow, "setups": longs}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--bars", required=True)
    ap.add_argument("--out", default=None)
    a = ap.parse_args()
    store, today = BarStore(Path(a.bars)), date.today()
    text = render(evaluate(store, today))
    rb = regime_block_test(store, today)
    text += ("\n\n## Does the Risk-off block help? (long setups, crypto exit) → "
             f"**{'allow longs in Risk-off' if rb['allow_in_risk_off'] else 'keep the block'}**\n\n"
             "| Days | Period | Result |\n|---|---|---|\n")
    for k, lbl in (("blocked", "Blocked (BTC trend < 40)"), ("allowed", "Allowed")):
        for p in ("older", "recent", "all"):
            text += f"| {lbl} | {p} | {_fmt(rb[k][p])} |\n"
    print(text)
    if a.out:
        Path(a.out).write_text(text + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()

