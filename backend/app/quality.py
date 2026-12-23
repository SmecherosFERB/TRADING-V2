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
    finite = np.isfinite(df[PRICES]).all(axis=1)  # non-finite prices are reported by their own check
    return ~finite | ((df["high"] >= top * (1 - TOL)) & (df["low"] <= bottom * (1 + TOL)))


SCHEMA = pa.DataFrameSchema(
    {c: pa.Column(float, [pa.Check.gt(0, name="positive_prices"),
                          pa.Check(lambda x: np.isfinite(x), element_wise=False, name="non_finite_price")],
                  coerce=True) for c in PRICES}
    | {"volume": pa.Column(float, pa.Check.ge(0, name="negative_volume"), coerce=True, nullable=True)},
    checks=[pa.Check(_hl_ok, name="high_low_consistency")],
    index=pa.Index(pa.DateTime, checks=[
        pa.Check(lambda i: pd.Series(i.is_unique and i.is_monotonic_increasing, index=[0]),
                 name="dates_unique_increasing")]),
    strict=False,
)


def _healthy(b: pd.DataFrame) -> bool:
    """The schema's rules in plain numpy: nearly every symbol passes here, and the slow validator only has to explain
    the few that don't."""
    if not {*PRICES, "volume"} <= set(b.columns) or not isinstance(b.index, pd.DatetimeIndex) or b.index.hasnans:
        return False
    try:
        p, volume = b[PRICES].to_numpy(dtype=float), b["volume"].to_numpy(dtype=float)
    except (TypeError, ValueError):
        return False
    o, h, low, c = p.T
    return bool(np.isfinite(p).all() and (p > 0).all() and not (volume < 0).any()
                and (h >= np.maximum(o, c) * (1 - TOL)).all() and (low <= np.minimum(o, c) * (1 + TOL)).all()
                and b.index.is_unique and b.index.is_monotonic_increasing)


LABEL = {"positive_prices": "zero or negative price", "non_finite_price": "non-finite price (inf)",
         "negative_volume": "negative volume", "invalid_data": "missing column or values that are not numbers",
         "high_low_consistency": "high/low outside the open-close range",
         "dates_unique_increasing": "duplicate or out-of-order dates"}


def _issue(check: str, severity: str, detail: str, first: pd.Timestamp | None) -> dict:
    return {"check": check, "severity": severity, "detail": detail,
            "first_date": first.date().isoformat() if first is not None else None}


def _located(check: str, pos: np.ndarray, b: pd.DataFrame, window_start: int) -> dict:
    """An issue at bar positions `pos`: an error if any is inside the recent window, else a warning."""
    recent = pos[pos >= window_start]
    severity = "error" if len(recent) else "warning"
    use = recent if len(recent) else pos
    first = b.index[use.min()] if len(use) else None
    more = f" (and {len(use) - 1} more)" if len(use) > 1 else ""
    when = f" on {first.date().isoformat()}" if first is not None else ""
    return _issue(check, severity, f"{LABEL[check]}{when}{more}", first)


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
        if not _healthy(b):
            SCHEMA.validate(b, lazy=True)
    except pa.errors.SchemaErrors as err:
        fc = err.failure_cases.copy()
        named, ctx, col = fc["check"].astype(str), fc["schema_context"].astype(str), fc["column"].astype(str)
        builtin = ctx.eq("Column") & named.str.startswith("greater_than")  # pandera names built-ins by their rule
        fc["check"] = np.select(
            [named.isin(list(LABEL)), builtin & col.isin(PRICES), builtin & col.eq("volume")],
            [named, "positive_prices", "negative_volume"], default="invalid_data")  # missing column, bad type…
        if (fc["check"] == "invalid_data").any():
            # structure problems make every row suspect: always an error, and nothing else is reliable
            return [_issue("invalid_data", "error", LABEL["invalid_data"], None)]
        bad_dates = (fc["check"] == "dates_unique_increasing").any()
        for check in ("positive_prices", "non_finite_price", "negative_volume", "high_low_consistency"):
            rows = fc[fc["check"] == check]
            if rows.empty:
                continue
            pos = np.flatnonzero(b.index.isin(pd.DatetimeIndex(rows["index"].dropna().unique())))
            out.append(_located(check, pos, b, window_start))
        if bad_dates:
            idx = b.index
            pos = np.flatnonzero(idx.duplicated() | np.r_[False, idx[1:] < idx[:-1]])
            out.append(_located("dates_unique_increasing", pos, b, window_start))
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
