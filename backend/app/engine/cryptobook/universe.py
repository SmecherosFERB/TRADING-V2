"""Which coins may be held, decided only from what was known on the day."""
from __future__ import annotations

import pandas as pd

STABLE = frozenset("""USDC BUSD TUSD USDP PAX USDS USDSB SUSD DAI FDUSD UST USTC AEUR EUR EURI GBP AUD TRY BRL RUB UAH NGN ZAR IDRT
BIDR BVND BKRW USDD USD1 XUSD BFUSD USDE RLUSD USDY U FRAX GUSD LUSD USDG KGST RWUSD""".split())
WRAPPED = frozenset("WBTC WBETH BETH BNSOL STETH WSTETH WETH CBBTC PAXG XAUT TBTC LDBTC".split())
LEVERAGED = ("UP", "DOWN", "BULL", "BEAR")
REAL_NAMES = frozenset("JUP SYRUP PUMP SUPER".split())   # end like a leveraged token but aren't one


STOCK_TOKENS_SINCE = pd.Timestamp("2026-06-01")          # Binance lists shares as "<ticker>B" (SPYB, AAPLB) since then


def is_coin(name: str, listed: pd.Timestamp | None = None) -> bool:
    """A real coin: no stablecoin, currency, wrapped copy, gold token, leveraged token or tokenised share."""
    base = name.split("#")[0]
    if listed is not None and listed >= STOCK_TOKENS_SINCE and base.endswith("B"):
        return False
    if base in STABLE or base in WRAPPED:
        return False
    return base in REAL_NAMES or not any(base.endswith(x) and len(base) > len(x) + 1 for x in LEVERAGED)


def lives(df: pd.DataFrame, max_gap_days: int = 2) -> list[pd.DataFrame]:
    """Split a price history at trading halts: after one, the same name is often another coin (LUNA) or another unit."""
    gap = df.index.to_series().diff() > pd.Timedelta(days=max_gap_days)
    return [part for _, part in df.groupby(gap.cumsum())]


def eligible(closes: pd.DataFrame, dollar_volume: pd.DataFrame, top: int, min_days: int, min_volume: float) -> pd.DataFrame:
    """True where a coin is among the `top` by median 30-day volume that day, old enough, liquid and still trading."""
    med = dollar_volume.rolling(30, min_periods=30).median()
    ok = closes.notna() & (closes.notna().cumsum() >= min_days) & (med >= min_volume)
    return ok & (med.where(ok).rank(axis=1, ascending=False, method="first") <= top)
