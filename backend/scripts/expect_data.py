"""Forty years of monthly returns above T-bills, of the Core book (no coins), the simple 60/40 and SPY, for "What to expect" (app/engine/expect.py).

Usage: uv run python scripts/expect_data.py   (downloads everything from Yahoo; writes app/research/monthly_excess.json)
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.engine.corebook.book import SIMPLE, SIMPLE_BAND  # noqa: E402
from app.engine.corebook.sleeves import week_ends  # noqa: E402
from scripts.corebook_history_lab import bond_returns, new_prices, old_prices  # noqa: E402
from scripts.corebook_macro_lab import START, book  # noqa: E402
from scripts.corebook_orders_lab import replay  # noqa: E402

SIDE, SEAM, LAST = 0.0010, "2007-06-01", "2026-11"
OUT = Path(__file__).resolve().parents[1] / "app" / "research" / "monthly_excess.json"


def monthly(daily: pd.Series) -> pd.Series:
    return (1 + daily).groupby(daily.index.to_period("M")).prod() - 1


def simple_mix(px: pd.DataFrame, bills: pd.Series, start: str) -> pd.Series:
    """The 60/40 as the app keeps it (scripts/small_account_lab.py)."""
    p = pd.DataFrame({"SPY": px["SPY"], "IEF": (1 + bond_returns(px).fillna(0.0)).cumprod()})[start:]
    return replay(p, pd.DataFrame(SIMPLE, index=p.index), bills[start:], SIMPLE_BAND, week_ends(p.index), side=SIDE)[0]


def months() -> pd.DataFrame:
    """Monthly returns in dollars: the Core book, the simple mix, SPY and T-bills."""
    parts = []
    for (px, bills), start in ((old_prices(), START), (new_prices(), SEAM)):
        days = pd.DataFrame({"core": book(px, bills, start, SIDE).pct_change(), "mix": simple_mix(px, bills, start).pct_change(), "spy": px["SPY"].pct_change()[start:], "bills": bills[start:]}).dropna()
        parts.append(days if start == SEAM else days[days.index < SEAM])
    return pd.concat(parts).apply(monthly).loc["1987-06":LAST]


def main() -> None:
    m = months()
    ex = m[["core", "mix", "spy"]].sub(m["bills"], axis=0).round(5)
    assert (ex.index == pd.period_range(ex.index[0], ex.index[-1], freq="M")).all()
    OUT.write_text(json.dumps({"from": str(ex.index[0]), "to": str(ex.index[-1]), "core": ex["core"].tolist(), "mix": ex["mix"].tolist(), "spy": ex["spy"].tolist()}) + "\n", encoding="utf-8")
    print(len(ex), "months;", "a year above T-bills:", (ex.mean() * 12).round(4).to_dict(), "swing:", (ex.std() * 12**0.5).round(4).to_dict())


if __name__ == "__main__":
    main()
