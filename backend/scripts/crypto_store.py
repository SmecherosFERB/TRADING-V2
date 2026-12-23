"""Turn scripts/binance_archive.py's files into the app's bar format, one file per life of a coin (LUNA, LUNA#2, …).

Usage:  uv run python scripts/crypto_store.py --archive DIR --out DIR     → OUT/crypto/<coin>.parquet
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pandas as pd  # noqa: E402

from app.engine.cryptobook import universe  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--archive", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    folder = a.out / "crypto"
    folder.mkdir(parents=True, exist_ok=True)
    n = 0
    for p in sorted((a.archive / "spot_1d").glob("*.parquet")):
        df = pd.read_parquet(p)
        if not universe.is_coin(p.stem, df.index[0]):
            continue
        df.index = pd.DatetimeIndex(df.index).normalize().rename("date")
        for i, part in enumerate(universe.lives(df)):
            part[["open", "high", "low", "close", "volume"]].to_parquet(folder / (p.stem + (f"#{i + 1}" if i else "") + ".parquet"))
            n += 1
    print(f"{n} coin histories")


if __name__ == "__main__":
    main()
