"""Crypto Pro's two averages on daily candles, long only and without leverage (spec 2026-12-23, "A slow rule for Crypto Pro").

Usage: uv run python scripts/crypto_pro_slow_lab.py   (downloads daily candles from Binance's public mirror)
"""
from __future__ import annotations

import json

import pandas as pd
import requests

FAST, SLOW, SIDE = 10, 50, 0.0012
HALVES = {"2018-06/2022": ("2018-01-01", "2022-06-30"), "07/2022-2026": ("2022-07-01", "2026-12-24"), "all": ("2018-01-01", "2026-12-24")}


def candles(symbol: str) -> pd.Series:
    start, rows = 1500000000000, []
    while True:
        r = requests.get("https://data-api.binance.vision/api/v3/klines", params={"symbol": symbol, "interval": "1d", "limit": 1000, "startTime": start}, timeout=30)
        r.raise_for_status()
        got = r.json()
        rows += got
        if len(got) < 1000:
            break
        start = got[-1][0] + 1
    return pd.Series([float(x[4]) for x in rows], index=pd.to_datetime([x[0] for x in rows], unit="ms"))


def stats(r: pd.Series) -> dict:
    curve = (1 + r).cumprod()
    return {"total": round(float(curve.iloc[-1] - 1), 3), "worst_fall": round(float((curve / curve.cummax().clip(lower=1) - 1).min()), 3),
            "sharpe": round(float(r.mean() / r.std() * 365**0.5), 2)}


def main() -> None:
    ok = True
    for symbol in ("BTCUSDT", "ETHUSDT"):
        c = candles(symbol)
        hold = c.pct_change()
        want = (c.rolling(FAST).mean() > c.rolling(SLOW).mean()).astype(float)      # known at the close, held from then on
        for name, (a, b) in HALVES.items():
            held = want.shift(1).loc[a:b].fillna(0.0)
            trades = held.diff().abs().fillna(held.iloc[0])
            rule, coin = stats(held * hold.loc[a:b] - trades * SIDE), stats(hold.loc[a:b])
            print(symbol, name, json.dumps({"rule": rule, "hold": coin, "trades": int(trades.sum()), "in_market": round(float(held.mean()), 2)}))
            if name != "all":
                ok = ok and rule["total"] > 0 and rule["worst_fall"] > coin["worst_fall"]
    print("preset:", ok)


if __name__ == "__main__":
    main()
