"""Each bot next to the simplest thing one could have done instead: hold its coin from the day it started."""
from __future__ import annotations

from datetime import UTC, date, datetime

import pandas as pd

from app.pro.presets import PRESETS
from app.store import BarStore

PAGE_START = 1000.0                    # the page's own starting balance


def _closes(store: BarStore, symbol: str | None) -> pd.Series:
    """Daily closes the app has stored for a coin; for gold, the gold fund GLD, which moves with it."""
    if not symbol:
        return pd.Series(dtype=float)
    market, name = ("stocks", "GLD") if symbol == "XAUUSD" else ("crypto", symbol.removesuffix("USDT"))
    b = store.load(market, name)
    return pd.Series(dtype=float) if b is None else b["close"].dropna().set_axis(b["close"].dropna().index.date)


def next_to_holding(bot: dict, state: dict, store: BarStore, today: date) -> dict:
    """`return_pct`: balance and open position against the money put in. `hold_pct`: its coin since the same day."""
    out = {"return_pct": None, "hold_pct": None, "hold_symbol": None}
    sim, settings = state.get("sim"), state.get("settings") or {}
    if not isinstance(sim, dict) or not isinstance(sim.get("balance"), int | float):
        return out
    own = PRESETS.get(bot["preset"], {}).get("settings", {})
    base = float(settings.get("startBalance") or own.get("startBalance") or PAGE_START) + float(sim.get("netDeposits") or 0)
    pos, open_ = sim.get("position"), 0.0
    if isinstance(pos, dict) and pos.get("symbol") != "XAUUSD" and len(c := _closes(store, pos.get("symbol"))):
        entry, size = float(pos.get("entryPrice") or 0), float(pos.get("size") or 0)
        opened = datetime.fromtimestamp(float(pos.get("entryTime") or 0) / 1000, UTC).date()
        if entry > 0 and c.index[-1] > opened:                     # a close from before the purchase says nothing about it
            open_ = max(-float(pos.get("margin") or 0), (float(c.iloc[-1]) - entry) * size * (pos.get("direction") or 1))
    if base > 0:
        out["return_pct"] = ((float(sim["balance"]) + open_) / base - 1) * 100
    coin = (state.get("view") or {}).get("coin")
    started = max(datetime.fromisoformat(bot["created_at"]).date(), datetime.fromtimestamp(float(sim.get("riskResetAt") or 0) / 1000, UTC).date())
    c = _closes(store, coin)
    since = c[(c.index >= started) & (c.index <= today)]
    if len(since) > 1:
        out |= {"hold_pct": (float(since.iloc[-1]) / float(since.iloc[0]) - 1) * 100, "hold_symbol": coin}
    return out
