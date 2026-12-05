"""Portfolio lab: does a correlation filter or a drawdown brake improve the stock trades taken as a real portfolio?

Usage:  uv run python scripts/portfolio_lab.py --bars ../data/bars [--out report.md]
Rule fixed before the run (docs/superpowers/specs/2026-12-05-portfolio-risk-and-ease-design.md): a variant is adopted
only if, in BOTH periods, MAR (total R ÷ |max drawdown|) is higher than the baseline's and total R is ≥ 90% of it.
"""
from __future__ import annotations

import argparse
import sys
from collections.abc import Callable
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.config import get_param  # noqa: E402
from app.engine.setups.base import clean  # noqa: E402
from app.store import BarStore  # noqa: E402
from scripts.strategy_lab import LONG_SETUPS, _symbols, cutoff_for, run_lab  # noqa: E402

MAX_OPEN = 8
CORR_MAX = 0.8
CORR_WINDOW = 126
BRAKE_DD = 10.0


def simulate(trades: list[dict], max_open: int = MAX_OPEN, corr_fn: Callable | None = None,
             brake: bool = False) -> list[dict]:
    """Trades taken in signal order (at most `max_open`, one per symbol), each with its size (1, or ½ under the
    brake). Equity counts a trade when it exits; the brake looks at the closed-trade equity on the signal day."""
    open_: list[dict] = []
    taken: list[dict] = []
    equity = peak = 0.0
    for t in sorted(trades, key=lambda x: (x["signal_date"], x["symbol"])):
        for o in sorted([o for o in open_ if o["exit_date"] < t["signal_date"]], key=lambda o: o["exit_date"]):
            equity += o["r"] * o["size"]
            peak = max(peak, equity)
            open_.remove(o)
        if len(open_) >= max_open or any(o["symbol"] == t["symbol"] for o in open_):
            continue
        if corr_fn is not None and open_ and corr_fn(t["symbol"], [o["symbol"] for o in open_], t["signal_date"]) >= CORR_MAX:
            continue
        size = 0.5 if brake and peak - equity >= BRAKE_DD else 1.0
        row = {**t, "size": size}
        open_.append(row)
        taken.append(row)
    return taken


def period_metrics(taken: list[dict]) -> dict:
    rs = [x["r"] * x["size"] for x in sorted(taken, key=lambda x: x["exit_date"])]
    cum = np.cumsum(rs) if rs else np.array([0.0])
    dd = float((cum - np.maximum.accumulate(np.concatenate([[0.0], cum]))[1:]).min()) if rs else 0.0
    total = float(sum(rs))
    return {"n": len(rs), "total_r": round(total, 2), "max_dd": round(min(dd, 0.0), 2),
            "mar": total / abs(dd) if dd < 0 else None}


def adopt(base: dict, cand: dict) -> bool:
    for p in ("older", "recent"):
        b, c = base[p], cand[p]
        if c["mar"] is None or b["mar"] is None or not (c["mar"] > b["mar"] and c["total_r"] >= 0.9 * b["total_r"]):
            return False
    return True


def make_corr_fn(store: BarStore, symbols: list[str]) -> Callable:
    closes = {}
    for s in symbols:
        b = store.load("stocks", s)
        if b is not None and len(b):
            closes[s] = clean(b)["close"]
    rets = np.log(pd.DataFrame(closes)).diff()
    idx = rets.index
    values = rets.to_numpy()
    col = {s: i for i, s in enumerate(rets.columns)}

    def corr(sym: str, others: list[str], day) -> float:
        if sym not in col:
            return 0.0
        end = idx.searchsorted(pd.Timestamp(day), side="right")
        win = values[max(0, end - CORR_WINDOW):end]
        a = win[:, col[sym]]
        best = 0.0
        for o in others:
            if o not in col:
                continue
            b = win[:, col[o]]
            ok = ~(np.isnan(a) | np.isnan(b))
            if ok.sum() >= 60:
                best = max(best, float(np.corrcoef(a[ok], b[ok])[0, 1]))
        return best

    return corr


def split(taken: list[dict], cut: date) -> dict:
    return {"older": period_metrics([x for x in taken if x["signal_date"] < cut]),
            "recent": period_metrics([x for x in taken if x["signal_date"] >= cut])}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--bars", required=True)
    ap.add_argument("--out", default=None)
    a = ap.parse_args()
    store = BarStore(Path(a.bars))
    today = date.today()
    cut = cutoff_for(today, get_param("validation.recent_years"))
    _rows, trades = run_lab(store, "stocks", LONG_SETUPS, {"live": {}}, today=today)
    ts = trades["live"]
    corr = make_corr_fn(store, _symbols(store, "stocks", "SPY"))
    variants = {"baseline": simulate(ts), "correlation filter": simulate(ts, corr_fn=corr),
                "drawdown brake": simulate(ts, brake=True)}
    res = {k: split(v, cut) for k, v in variants.items()}
    passed = {k: adopt(res["baseline"], res[k]) for k in ("correlation filter", "drawdown brake")}
    if all(passed.values()):
        res["both"] = split(simulate(ts, corr_fn=corr, brake=True), cut)
        passed["both"] = adopt(res["baseline"], res["both"])
    lines = ["# Portfolio lab (stocks, max 8 open, one per symbol)", "",
             "| Variant | Period | Trades | Total R | Max drawdown (R) | MAR | Adopted |", "|---|---|---:|---:|---:|---:|---|"]
    for k, r in res.items():
        for p in ("older", "recent"):
            m = r[p]
            mar = f"{m['mar']:.2f}" if m["mar"] is not None else "n/a"
            lines.append(f"| {k} | {p} | {m['n']} | {m['total_r']:+.1f} | {m['max_dd']:.1f} | {mar} | "
                         f"{'' if k == 'baseline' else ('yes' if passed.get(k) else 'no')} |")
    text = "\n".join(lines)
    print(text)
    if a.out:
        Path(a.out).write_text(text + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
