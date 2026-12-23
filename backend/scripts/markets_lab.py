"""Round 8: intraday momentum in ten ETFs (rules in the spec).

Usage:  uv run python scripts/markets_lab.py --bars DIR --etfs DIR
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from app.engine.intraday import DAYS, OPEN  # noqa: E402
from scripts.edge_stats import bill_returns, line, parts, rule1  # noqa: E402
from scripts.intraday_lab import backtest, grids, load  # noqa: E402

COST = {"SPY": 0.5, "QQQ": 0.5, "IWM": 0.5, "DIA": 0.5, "TLT": 0.5, "GLD": 0.5, "SMH": 1.0, "XLE": 1.0, "USO": 1.0, "EEM": 1.5}   # bp a side
LAST = 15 * 60 + 30 - OPEN


def last_half_hour(g: dict[str, np.ndarray], cost: float, big: bool) -> pd.Series:
    """Hold the direction of the day from 15:30 to the close; `big`: only when the move beats its 14-day average.
    Days that end early have no 15:30 and are skipped."""
    n = len(g["days"])
    final = g["close"][np.arange(n), g["last"]]
    before = np.r_[np.nan, final[:-1]]
    full = g["last"] > LAST
    move = np.where(full, g["close"][:, LAST - 1] / before - 1, np.nan)
    entry = np.where(np.isnan(g["open"][:, LAST]), g["close"][:, LAST - 1], g["open"][:, LAST])
    usual = pd.Series(np.abs(move)).rolling(DAYS, min_periods=DAYS - 3).mean().shift(1).to_numpy()
    side = np.sign(np.nan_to_num(move))
    if big:
        side = np.where(np.abs(np.nan_to_num(move)) > usual, side, 0.0)
    ret = side * (final / entry - 1) - np.abs(side) * cost * 2
    return pd.Series(np.nan_to_num(ret), g["days"])[DAYS + 1:]


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--bars", type=Path, required=True)
    ap.add_argument("--etfs", type=Path, required=True)
    a = ap.parse_args()
    rf = bill_returns(a.etfs)
    got: dict[tuple[str, int], dict[str, pd.Series]] = {(c, k): {} for c in ("I3", "I4", "I5") for k in (1, 2)}
    for t, bp in COST.items():
        bars = load(a.bars, t)
        g = grids(bars)
        for k in (1, 2):
            cost = bp / 10_000 * k
            got["I3", k][t] = backtest(bars, 1.0, cost)["ret"]
            got["I4", k][t], got["I5", k][t] = last_half_hour(g, cost, False), last_half_hour(g, cost, True)
    for c in ("I3", "I4", "I5"):
        books = {k: pd.DataFrame(got[c, k]).fillna(0.0).mean(axis=1) for k in (1, 2)}
        rets = {k: b + rf.reindex(b.index).fillna(0.0) for k, b in books.items()}
        x1, x2 = (parts(rets[k], rf, 252) for k in (1, 2))
        alone = {t: r.mean() / r.std() * 252 ** 0.5 for t, r in got[c, 1].items()}
        checks = {**rule1(x1, x2), "7 of 10 markets": sum(v > 0 for v in alone.values()) >= 7}
        print("\n" + line(c, x1) + "\n" + line(f"{c} ×2 costs", x2))
        print("  alone:", {t: round(v, 2) for t, v in alone.items()})
        print("  before costs:", round(float((books[1] * 2 - books[2]).mean() / (books[1] * 2 - books[2]).std() * 252 ** 0.5), 2))
        print("  PASS" if all(checks.values()) else f"  FAIL {[x for x, v in checks.items() if not v]}")


if __name__ == "__main__":
    main()
