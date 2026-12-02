"""Write app/data/us_static_universe.csv from one TradingView scanner query (offline fallback list)."""
from __future__ import annotations

import csv
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.config import get_param  # noqa: E402
from app.providers.universe import STATIC_CSV, fetch_tradingview_rows, is_common  # noqa: E402


def main() -> None:
    min_price = get_param("universe.min_price")
    min_dv = get_param("universe.min_dollar_volume")
    rows = [r for r in fetch_tradingview_rows(min_price)
            if r["close"] > min_price and r["close"] * r["avg_volume"] >= min_dv
            and is_common(r["symbol"])]
    STATIC_CSV.parent.mkdir(parents=True, exist_ok=True)
    with STATIC_CSV.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["symbol", "sector"])
        for r in rows:
            w.writerow([r["symbol"], r["sector"]])
    print(f"wrote {len(rows)} symbols to {STATIC_CSV}")


if __name__ == "__main__":
    main()
