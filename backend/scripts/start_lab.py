"""A newcomer's question: the whole sum at once, or a sixth in each of six months? (spec: "Everything at once, or in six parts?")

Usage: uv run python scripts/start_lab.py   (reads app/research/monthly_excess.json; prints the numbers the app shows)
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.engine.expect import HISTORY, KEPT  # noqa: E402

PARTS, YEAR, SUM = 6, 12, 10_000


def compare(ex: np.ndarray, parts: int = PARTS) -> dict:
    """Per $10,000 after a year, above T-bills; every month of the history is a start."""
    windows = np.lib.stride_tricks.sliding_window_view(ex, YEAR)
    growth = np.cumprod(1 + windows[:, ::-1], axis=1)[:, ::-1]                   # from the start of month k to the end of the year
    once, spread = SUM * (growth[:, 0] - 1), SUM * (growth[:, :parts].mean(axis=1) - 1)
    return {"starts": len(once), "ahead": float((once > spread).mean()), "more": float((once - spread).mean()),
            "worst_once": float(once.min()), "worst_parts": float(spread.min()),
            "bad_once": float(np.percentile(once, 10)), "bad_parts": float(np.percentile(spread, 10))}


def main() -> None:
    h = json.loads(HISTORY.read_text(encoding="utf-8"))
    for name in ("core", "spy"):
        x = np.array(h[name])
        for label, y in (("as it was", x), ("a quarter of the gain taken off", x - (1 - KEPT) * x.mean())):
            print(f"{name:5s} {label:32s}", {k: round(v, 3) for k, v in compare(y).items()})


if __name__ == "__main__":
    main()
