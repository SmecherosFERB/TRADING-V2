"""Forward-track every confirmed/watch signal to its outcome using the same rules as the odds engine."""
from __future__ import annotations

import sqlite3

import pandas as pd

from app import db
from app.config import get_param, strategy_scope
from app.engine.odds import exit_kwargs, simulate_from_levels
from app.store import BarStore


def update_outcomes(conn: sqlite3.Connection, store: BarStore, costs: dict[str, float]) -> int:
    p = get_param("odds")
    changed = 0
    for row in db.open_outcomes(conn):
        bars = store.load(row["market"], row["symbol"])
        if bars is None or bars.empty:
            continue
        start = int((bars.index <= pd.Timestamp(row["signal_date"])).sum())
        after = bars.iloc[start:]
        trigger = row["entry"] if row["entry_type"] == "buy_stop" else None
        with strategy_scope(row.get("setup")):  # trailing limits of the signal's own strategy
            ex = exit_kwargs(row["exit_mode"], row["market"], row["direction"], bars, start)
        out = simulate_from_levels(after, row["entry_type"], trigger, row["stop"], p["target_r"],
                                   p["max_bars"], p["trigger_bars"], costs[row["market"]],
                                   target=row["target_2r"], **ex)
        if out.state == "pending" and row["state"] == "pending":
            continue
        db.update_outcome(conn, row["signal_id"], out)
        changed += 1
    return changed
