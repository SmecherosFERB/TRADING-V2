"""Data-quality checks on daily price bars (pandera), run before setups and statistics use them."""
from __future__ import annotations

from datetime import date

import numpy as np
import pandas as pd
import pandera.pandas as pa

from app.config import get_param
from app.engine.context import trading_days_until

PRICES = ["open", "high", "low", "close"]
TOL = 0.005  # adjusted prices can leave the high a hair below the close


def _hl_ok(df: pd.DataFrame) -> pd.Series:
    top = df[["open", "close"]].max(axis=1)
    bottom = df[["open", "close"]].min(axis=1)
    return (df["high"] >= top * (1 - TOL)) & (df["low"] <= bottom * (1 + TOL))


SCHEMA = pa.DataFrameSchema(
    {c: pa.Column(float, pa.Check.gt(0, name="positive_prices"), coerce=True) for c in PRICES}
    | {"volume": pa.Column(float, pa.Check.ge(0, name="negative_volume"), coerce=True, nullable=True)},
    checks=[pa.Check(_hl_ok, name="high_low_consistency")],
    index=pa.Index(pa.DateTime, checks=[
        pa.Check(lambda i: pd.Series(i.is_unique and i.is_monotonic_increasing, index=[0]),
                 name="dates_unique_increasing")]),
    strict=False,
)

LABEL = {"positive_prices": "zero or negative price", "negative_volume": "negative volume",
         "high_low_consistency": "high/low outside the open-close range",
         "dates_unique_increasing": "duplicate or out-of-order dates"}


def _issue(check: str, severity: str, detail: str, first: pd.Timestamp | None) -> dict:
    return {"check": check, "severity": severity, "detail": detail,
            "first_date": first.date().isoformat() if first is not None else None}


def check_bars(bars: pd.DataFrame, market: str, session: date) -> list[dict]:
    """Problems found in one symbol's bars. Errors only inside the last `quality.error_window` bars (the window
    the setups read); the same problems in older history are warnings. Rows with missing prices are ignored
    (the engine drops them)."""
    q = get_param("quality", market)
    b = bars.dropna(subset=PRICES)
    if b.empty:
        return [_issue("positive_prices", "error", "no usable bars", None)]
    window_start = max(0, len(b) - int(q["error_window"]))
    out: list[dict] = []
    try:
        SCHEMA.validate(b, lazy=True)
    except pa.errors.SchemaErrors as err:
        fc = err.failure_cases.copy()
        ctx, col = fc["schema_context"].astype(str), fc["column"].astype(str)
        fc["check"] = np.select(
            [ctx.eq("Index"), ctx.eq("Column") & col.isin(PRICES), ctx.eq("Column") & col.eq("volume")],
            ["dates_unique_increasing", "positive_prices", "negative_volume"], default="high_low_consistency")
        for check in ("positive_prices", "negative_volume", "high_low_consistency"):
            rows = fc[fc["check"] == check]
            if rows.empty:
                continue
            pos = np.flatnonzero(b.index.isin(pd.DatetimeIndex(rows["index"].dropna().unique())))
            recent = pos[pos >= window_start]
            severity = "error" if len(recent) else "warning"
            use = recent if len(recent) else pos
            first = b.index[use.min()] if len(use) else None
            more = f" (and {len(use) - 1} more)" if len(use) > 1 else ""
            when = f" on {first.date().isoformat()}" if first is not None else ""
            out.append(_issue(check, severity, f"{LABEL[check]}{when}{more}", first))
        if (fc["check"] == "dates_unique_increasing").any():
            dup = b.index[b.index.duplicated()]
            out.append(_issue("dates_unique_increasing", "error", LABEL["dates_unique_increasing"],
                              dup[0] if len(dup) else None))
    recent_close = b["close"].iloc[window_start:]
    moves = recent_close[recent_close > 0].pct_change().abs()
    big = moves[moves > q["max_move"]]
    if len(big):
        out.append(_issue("big_move", "warning",
                          f"daily move of {big.max() * 100:.0f}% on {big.idxmax().date().isoformat()} — possible "
                          "unhandled split or bad tick", big.index[0]))
    last = b.index[-1].date()
    lag = trading_days_until(last, session, market) if last < session else 0
    if lag > q["stale_days"]:
        out.append(_issue("stale", "warning", f"last bar {last.isoformat()} is {lag} trading days old", b.index[-1]))
    return out
