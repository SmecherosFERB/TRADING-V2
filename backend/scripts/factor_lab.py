"""Factor lab (design 2026-12-12, U7): does each score part, the total score, or the stop distance predict R?

Usage:  uv run python scripts/factor_lab.py --bars <bars dir> --market stocks|crypto [--members <csv>] [--out report.md]

Every historical trade's score parts are rebuilt as of its signal date (scripts/score_lab.py, no look-ahead). Rule
(fixed before any run): a number "predicts" only if its mean monthly IC is > 0 with t ≥ 2 in BOTH periods and its top
quintile's average R beats the bottom's in both. Only a number that passes may be used to rank BUYs.
"""
from __future__ import annotations

import argparse
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.config import get_param  # noqa: E402
from app.engine.factors import factor_test  # noqa: E402
from app.store import BarStore  # noqa: E402
from scripts.score_lab import COMPONENTS, LABEL, build_rows  # noqa: E402
from scripts.strategy_lab import cutoff_for  # noqa: E402

BENCH = {"stocks": "SPY", "crypto": "BTC"}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--bars", required=True)
    ap.add_argument("--market", default="stocks", choices=["stocks", "crypto"])
    ap.add_argument("--members", default=None)
    ap.add_argument("--out", default=None)
    a = ap.parse_args()
    store = BarStore(Path(a.bars))
    today = date.today()
    cut = cutoff_for(today, int(get_param("validation.recent_years")))
    setups = [s for s in ("pullback", "high52", "momentum_burst")
              if get_param(f"strategies.{s}.enabled") and get_param(f"strategies.{s}.markets.{a.market}")]
    rows = build_rows(store, a.market, setups, BENCH[a.market], today=today)
    if a.members:
        from scripts.account_lab import Members
        m = Members(Path(a.members))
        rows = [r for r in rows if r["symbol"] in m.on(r["signal_date"])]
    weights = get_param("scoring.weights", a.market)
    for r in rows:
        r.update(r["u"])
        r["score"] = sum(r["u"][c] * weights[c] for c in COMPONENTS)
        r["stop_distance"] = r.get("risk_frac")
    keys = [*COMPONENTS, "score", "stop_distance"]
    lines = [f"# Factor lab — {a.market}{' (point-in-time S&P 500 members)' if a.members else ''}",
             f"{len(rows)} trades · recent period from {cut} · rule: mean monthly IC > 0 with t ≥ 2 in both periods, "
             "and top quintile R > bottom quintile R in both", "",
             "| Number | Older: IC (t) · top/bottom R | Recent: IC (t) · top/bottom R | Predicts |", "|---|---|---|---|"]

    def f(p: dict) -> str:
        if p["ic"] is None:
            return "n/a"
        t = "n/a" if p["t"] is None else f"{p['t']:.1f}"
        tb = "" if p["top_r"] is None else f" · {p['top_r']:+.3f} / {p['bottom_r']:+.3f}R"
        return f"{p['ic']:+.3f} ({t}){tb}"
    for k in keys:
        res = factor_test(rows, k, cut)
        lines.append(f"| {LABEL.get(k, k.replace('_', ' '))} | {f(res['older'])} | {f(res['recent'])} | {'✅' if res['predicts'] else '❌'} |")
    text = "\n".join(lines)
    print(text)
    if a.out:
        Path(a.out).write_text(text + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
