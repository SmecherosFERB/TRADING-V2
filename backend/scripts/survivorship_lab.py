"""U3: the stock adoption rules re-run on point-in-time S&P 500 members (design 2026-12-12, unchanged rules).

Usage:  uv run python scripts/survivorship_lab.py --stocks <bars of every member> --members <csv> [--json out.json]

- Signal strategy on stocks: "supported" if its expectancy after costs is positive in BOTH periods, counting only
  trades whose stock was a member on the signal day.
- Momentum portfolio (stocks): "supported" if it beats the equal-weight point-in-time member universe (same
  rebalance) in BOTH periods.
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pandas as pd  # noqa: E402

from app.config import get_param  # noqa: E402
from app.engine import portfolios as pf  # noqa: E402
from app.engine.costs import cost_of  # noqa: E402
from app.engine.setups.base import clean  # noqa: E402
from app.store import BarStore  # noqa: E402
from scripts.account_lab import Members, load, masked  # noqa: E402
from scripts.strategy_lab import cutoff_for, run_lab  # noqa: E402

SIGNALS = ("pullback", "high52", "momentum_burst")


def expectancy(trades: list[dict]) -> dict:
    rs = [t["r"] for t in trades]
    return {"n": len(rs), "expectancy": sum(rs) / len(rs) if rs else None,
            "win_rate": sum(r > 0 for r in rs) / len(rs) if rs else None}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--stocks", required=True)
    ap.add_argument("--members", required=True)
    ap.add_argument("--json", default=None)
    a = ap.parse_args()
    store, members = BarStore(Path(a.stocks)), Members(Path(a.members))
    today = date.today()
    cut = cutoff_for(today, int(get_param("validation.recent_years")))
    out: dict = {"recent_from": cut.isoformat(), "signals": {}, "momentum": {}}
    _, trades = run_lab(store, "stocks", list(SIGNALS), {"live": {}}, today=today)
    pit = [t for t in trades["live"] if t["symbol"] in members.on(t["signal_date"])]
    lines = ["# Stock rules on point-in-time S&P 500 members", "", "| Strategy | Older | Recent | Supported |", "|---|---|---|---|"]
    for sid in SIGNALS:
        ts = [t for t in pit if t["setup"] == sid]
        old, rec = expectancy([t for t in ts if t["signal_date"] < cut]), expectancy([t for t in ts if t["signal_date"] >= cut])
        ok = all(x["expectancy"] is not None and x["expectancy"] > 0 for x in (old, rec))
        out["signals"][sid] = {"older": old, "recent": rec, "supported": ok}
        f = lambda x: "n/a" if x["expectancy"] is None else f"{x['expectancy']:+.3f}R × {x['n']}"  # noqa: E731
        lines.append(f"| {sid} | {f(old)} | {f(rec)} | {'✅' if ok else '❌'} |")
    p = get_param("strategies.momentum_portfolio")["stocks"]
    spy = clean(store.load("stocks", "SPY"))["close"]
    closes = masked(load(store, "stocks", skip=("SPY", "QQQ")), members)
    idx = spy.index
    days = [d for d in pf.rebalance_days(idx, p["rebalance"]) if d >= pd.Timestamp("2017-11-30")]
    sched = pf.momentum_schedule(closes, spy, days, p["lookback_days"], p["skip_days"], p["holdings"], p["market_filter"],
                                 p.get("min_price", 0))
    ew = pf.equal_weight_schedule(closes, days, min_history=p["lookback_days"] + 1)
    filled = {k: v.ffill() for k, v in closes.items()}
    cost = cost_of("stocks")
    eq_m, _ = pf.run_schedule(filled, sched, cost)
    eq_e, _ = pf.run_schedule(filled, ew, cost)
    eq_m, eq_e = eq_m[eq_m.index >= days[0]], eq_e[eq_e.index >= days[0]]
    s_m, s_e = pf.split_stats(eq_m, pd.Timestamp(cut)), pf.split_stats(eq_e, pd.Timestamp(cut))
    ok = all(s_m[k]["cagr"] is not None and s_e[k]["cagr"] is not None and s_m[k]["cagr"] > s_e[k]["cagr"] for k in ("older", "recent"))
    out["momentum"] = {"momentum": s_m, "universe": s_e, "supported": ok}
    pct = lambda x: "n/a" if x is None else f"{x * 100:+.1f}%"  # noqa: E731
    lines += ["", f"Momentum portfolio (stocks): {pct(s_m['older']['cagr'])} / {pct(s_m['recent']['cagr'])} a year vs the "
              f"equal-weight member universe {pct(s_e['older']['cagr'])} / {pct(s_e['recent']['cagr'])} (older / recent); "
              f"max DD {pct(s_m['all']['max_drawdown'])} vs {pct(s_e['all']['max_drawdown'])} → {'✅ supported' if ok else '❌ not supported'}"]
    text = "\n".join(lines)
    print(text)
    if a.json:
        Path(a.json).write_text(json.dumps(out, indent=1, default=str), encoding="utf-8")


if __name__ == "__main__":
    main()
