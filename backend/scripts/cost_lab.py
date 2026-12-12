"""D1 (docs/superpowers/specs/2026-12-13-strategy-improvements-design.md): does each signal strategy survive double costs?

Usage:  uv run python scripts/cost_lab.py --stocks <member bars> --members <csv> --crypto <bars> [--json out.json]

Rule (fixed before the run): a strategy × market stays on by default only if its expectancy is > 0 in BOTH periods
with the round-trip cost doubled. Stocks on point-in-time S&P 500 members.
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.config import get_param  # noqa: E402
from app.store import BarStore  # noqa: E402
from scripts.account_lab import Members  # noqa: E402
from scripts.strategy_lab import cutoff_for, run_lab  # noqa: E402

SIGNALS = ("pullback", "high52", "momentum_burst")
BENCH = {"stocks": "SPY", "crypto": "BTC"}


def exp(ts: list[dict]) -> dict:
    rs = [t["r"] for t in ts]
    return {"n": len(rs), "expectancy": round(sum(rs) / len(rs), 4) if rs else None}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--stocks", required=True)
    ap.add_argument("--members", required=True)
    ap.add_argument("--crypto", required=True)
    ap.add_argument("--json", default=None)
    a = ap.parse_args()
    today = date.today()
    cut = cutoff_for(today, int(get_param("validation.recent_years")))
    members = Members(Path(a.members))
    out, lines = {}, ["# Double-cost check (D1)", f"recent period from {cut}", "",
                      "| Strategy | Market | Older (2× costs) | Recent (2× costs) | Stays on |", "|---|---|---|---|---|"]
    for market, path in (("stocks", a.stocks), ("crypto", a.crypto)):
        on = [s for s in SIGNALS if get_param(f"strategies.{s}.enabled") and get_param(f"strategies.{s}.markets.{market}")]
        if not on:
            continue
        doubled = 2 * float(get_param(f"costs.{market}"))
        _, t = run_lab(BarStore(Path(path)), market, on, {"2x": {f"costs.{market}": doubled}}, today=today, benchmark=BENCH[market])
        ts = t["2x"]
        if market == "stocks":
            ts = [x for x in ts if x["symbol"] in members.on(x["signal_date"])]
        for sid in on:
            mine = [x for x in ts if x["setup"] == sid]
            old, rec = exp([x for x in mine if x["signal_date"] < cut]), exp([x for x in mine if x["signal_date"] >= cut])
            ok = all(p["expectancy"] is not None and p["expectancy"] > 0 for p in (old, rec))
            out[f"{sid}:{market}"] = {"older": old, "recent": rec, "stays_on": ok, "cost": doubled}
            f = lambda p: "n/a" if p["expectancy"] is None else f"{p['expectancy']:+.3f}R × {p['n']}"  # noqa: E731
            lines.append(f"| {sid} | {market} | {f(old)} | {f(rec)} | {'✅' if ok else '❌'} |")
    text = "\n".join(lines)
    print(text)
    if a.json:
        Path(a.json).write_text(json.dumps(out, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
