"""Download Binance's public archive (data.binance.vision): every USDT coin that ever traded, delisted ones included.

A backtest on today's coin list only knows the survivors. This archive also has the dead (LUNA, FTT, …), so a universe
can be picked as it was on each day. Monthly files; what is already on disk is not fetched again.

Usage:  uv run python scripts/binance_archive.py --out DIR [--what spot perp funding] [--symbols BTC ETH] [--interval 1d]
Writes  DIR/spot_1d/BTC.parquet (open high low close volume quote_volume), DIR/funding/BTC.parquet (rate, hours).
"""
from __future__ import annotations

import argparse
import io
import re
import sys
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import quote

import pandas as pd
import requests

LIST = "https://s3-ap-northeast-1.amazonaws.com/data.binance.vision"
FILES = "https://data.binance.vision"
ROOTS = {"spot": "data/spot/monthly/klines/", "perp": "data/futures/um/monthly/klines/",
         "funding": "data/futures/um/monthly/fundingRate/"}
KLINE = ["open_time", "open", "high", "low", "close", "volume", "close_time", "quote_volume", "trades", "tb", "tq", "x"]
session = requests.Session()
session.mount("https://", requests.adapters.HTTPAdapter(pool_maxsize=40, max_retries=4))


def listing(prefix: str, folders: bool) -> list[str]:
    """All folder names or file keys under a prefix (the bucket answers 1,000 at a time)."""
    out, marker = [], ""
    pattern = r"<CommonPrefixes><Prefix>([^<]+)" if folders else r"<Key>([^<]+\.zip)</Key>"
    while True:
        url = f"{LIST}?prefix={quote(prefix)}" + ("&delimiter=/" if folders else "") + (f"&marker={quote(marker)}" if marker else "")
        text = session.get(url, timeout=60).text
        found = re.findall(pattern, text)
        out += found
        if "<IsTruncated>true" not in text or not found:
            return out
        marker = found[-1] if folders else re.findall(r"<Key>([^<]+)</Key>", text)[-1]


def rows(key: str) -> pd.DataFrame | None:
    r = session.get(f"{FILES}/{key}", timeout=60)
    if r.status_code != 200:
        return None
    with zipfile.ZipFile(io.BytesIO(r.content)) as z:
        return pd.read_csv(z.open(z.namelist()[0]), header=None, low_memory=False)


def as_time(ms: pd.Series) -> pd.Series:
    """Milliseconds, or microseconds in the spot files since 2025."""
    x = pd.to_numeric(ms)
    return pd.to_datetime(x.where(x < 1e14, x // 1000), unit="ms")


def symbol(kind: str, pair: str, interval: str, out: Path) -> str | None:
    name = pair.removesuffix("USDT")
    path = out / (f"{kind}_{interval}" if kind != "funding" else kind) / f"{name}.parquet"
    if path.exists():
        return None
    parts = [rows(k) for k in listing(f"{ROOTS[kind]}{pair}/" + (f"{interval}/" if kind != "funding" else ""), False)]
    parts = [p[pd.to_numeric(p[0], errors="coerce").notna()] for p in parts if p is not None]
    if not parts:
        return name
    df = pd.concat(parts)
    if kind == "funding":
        df = pd.DataFrame({"time": as_time(df[0]), "hours": pd.to_numeric(df[1]), "rate": pd.to_numeric(df[2])}).set_index("time")
    else:
        df.columns = KLINE[:df.shape[1]]
        df = df.assign(time=as_time(df["open_time"])).set_index("time")[["open", "high", "low", "close", "volume", "quote_volume"]].astype(float)
    path.parent.mkdir(parents=True, exist_ok=True)
    df[~df.index.duplicated()].sort_index().to_parquet(path)
    return None


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--what", nargs="+", default=["spot", "funding"], choices=list(ROOTS))
    ap.add_argument("--symbols", nargs="*")
    ap.add_argument("--interval", default="1d")
    a = ap.parse_args()
    for kind in a.what:
        pairs = [f"{s}USDT" for s in a.symbols] if a.symbols else [
            p for p in (x.split("/")[-2] for x in listing(ROOTS[kind], True)) if p.endswith("USDT")]
        with ThreadPoolExecutor(24) as pool:
            missing = [m for m in pool.map(lambda p, k=kind: symbol(k, p, a.interval, a.out), pairs) if m]
        print(f"{kind}: {len(pairs) - len(missing)} of {len(pairs)} coins" + (f"; no files: {', '.join(missing[:20])}" if missing else ""), flush=True)


if __name__ == "__main__":
    sys.exit(main())
