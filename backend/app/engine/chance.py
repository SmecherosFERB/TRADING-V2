"""Do the signals beat chance? Every closed live signal next to random stocks or coins bought at the same moment.

A signal that only rides the market looks good in a rising market. Its fair rival is any other name from the same list,
bought the same day, with the same exit rule and costs and a stop just as far away for its usual daily range. The
backtest of this question (scripts/twin_lab.py, 36,000 stock trades since 2008) said no for every signal strategy, so they
run without money; this is the live side, which may one day say yes (design: specs/2026-12-23-new-edges-program.md).
"""
from __future__ import annotations

import logging
import math
import random

import numpy as np
import pandas as pd

from app import db
from app.config import get_param, strategy_scope
from app.engine.actions import STRATEGY_NAMES
from app.engine.costs import cost_of
from app.engine.odds import exit_kwargs, simulate_from_levels
from app.engine.setups.base import clean
from app.indicators import atr
from app.store import BarStore

log = logging.getLogger(__name__)
TWINS, MIN_TRADES, MIN_T, PER_RUN = 20, 100, 2.0, 40
CLOSED = ("target", "stop", "expired", "trail")

DDL = "CREATE TABLE IF NOT EXISTS chance(signal_id INTEGER PRIMARY KEY, random_r REAL NOT NULL, twins INTEGER NOT NULL)"


def weekly_t(d: pd.DataFrame) -> tuple[float, int]:
    """t of (signal − random) with every calendar week as one observation: trades of one week are not independent."""
    w = (d["r"] - d["twin"]).groupby(d["day"].dt.to_period("W")).mean()
    if len(w) < 3 or not w.std() > 0:
        return 0.0, len(w)
    return float(w.mean() / (w.std() / math.sqrt(len(w)))), len(w)


def _usual_range(bars: pd.DataFrame, day: pd.Timestamp) -> float | None:
    """Average daily range at `day` as a share of the price, if the symbol traded then and has some history."""
    seen = bars.loc[:day]
    if len(seen) < 60 or seen.index[-1] != day:
        return None
    x = float(atr(seen.iloc[-60:]).iloc[-1] / seen["close"].iloc[-1])
    return x if x > 0 else None


def random_result(trade: dict, bars: dict[str, pd.DataFrame], cost: float) -> tuple[float, int] | None:
    """(average R, how many) of random names bought when the signal was; None while some could still be open."""
    # a buy stop fills days later, usually after a rise: its rivals must not start before that
    day = pd.Timestamp(trade["entry_date"] if trade["entry_type"] == "buy_stop" else trade["signal_date"])
    own = bars.get(trade["symbol"])
    base = _usual_range(own, day) if own is not None else None
    if base is None:
        return None
    stop = abs(float(trade["entry"]) - float(trade["stop"])) / float(trade["entry"])
    names = sorted(s for s in bars if s != trade["symbol"])
    random.Random(trade["id"]).shuffle(names)
    with strategy_scope(trade["setup"]):
        ex = exit_kwargs(trade["exit_mode"], trade["market"], "long")
        longest = max(int(get_param("odds.max_bars")), int(ex["trail_max_bars"]))
    if len(own.loc[day:]) <= longest + 1:
        return None
    rs = []
    for s in names:
        b = bars[s]
        if (usual := _usual_range(b, day)) is None:
            continue
        i = b.index.get_loc(day)
        leg = b.iloc[i + 1:i + 2 + longest]
        if len(leg) == 0:
            continue
        with strategy_scope(trade["setup"]):
            kw = exit_kwargs(trade["exit_mode"], trade["market"], "long", b, i + 1)
        level = float(leg["open"].iloc[0]) * (1 - min(0.9, stop * usual / base))
        r = simulate_from_levels(leg, "next_open", None, level, get_param("odds.target_r"), get_param("odds.max_bars"),
                                 cost=cost, ended=True, **kw).r
        if r is not None:
            rs.append(r)
        if len(rs) >= TWINS:
            break
    return (float(np.mean(rs)), len(rs)) if len(rs) >= 10 else None


def update(conn, store: BarStore, market: str) -> int:
    """After a run: the random rivals of closed live signals that have none yet. Returns how many were added."""
    conn.execute(DDL)
    known = {r[0] for r in conn.execute("SELECT signal_id FROM chance")}
    todo = [t for t in db.tracked_trades(conn, market) if t["id"] not in known and t["state"] in CLOSED
            and t["r"] is not None and t["direction"] == "long" and t["entry_date"] and t["setup"] in STRATEGY_NAMES]
    if not todo:
        return 0
    skip = set(get_param("strategies.core_book.enabled") and _core(market) or ()) | set(get_param(f"universe.benchmarks.{market}"))
    bars = {p.stem: clean(b) for p in sorted((store.root / market).glob("*.parquet"))
            if p.stem not in skip and (b := store.load(market, p.stem)) is not None and len(b) >= 60}
    n = 0
    for t in sorted(todo, key=lambda t: t["signal_date"])[:PER_RUN]:
        if (got := random_result(t, bars, cost_of(market))) is not None:
            conn.execute("INSERT OR REPLACE INTO chance(signal_id, random_r, twins) VALUES (?,?,?)", (t["id"], *got))
            n += 1
    conn.commit()
    return n


def _core(market: str) -> list[str]:
    from app.engine.portfolio_track import core_symbols

    return core_symbols()[market]


def verdict(n: int, diff: float, t: float) -> str:
    if n < MIN_TRADES:
        return "too_early"
    return "beats_chance" if diff > 0 and t >= MIN_T else "no_better"


def scoreboard(conn) -> dict[tuple[str, str], dict]:
    """(strategy, market) → {live, backtest, money}: signals against random rivals."""
    conn.execute(DDL)
    rivals = {r[0]: r[1] for r in conn.execute("SELECT signal_id, random_r FROM chance")}
    trades = [t for t in db.tracked_trades(conn) if t["id"] in rivals]
    out = {}
    for sid in STRATEGY_NAMES:
        for market in ("stocks", "crypto"):
            d = pd.DataFrame([{"day": pd.Timestamp(t["signal_date"]), "r": float(t["r"]), "twin": rivals[t["id"]]}
                              for t in trades if t["setup"] == sid and t["market"] == market])
            live = {"n": len(d), "signal_r": None, "random_r": None, "t": None, "verdict": "too_early"}
            if len(d):
                t, _ = weekly_t(d)
                live = {"n": len(d), "signal_r": round(float(d["r"].mean()), 4), "random_r": round(float(d["twin"].mean()), 4),
                        "t": round(t, 2), "verdict": verdict(len(d), float((d["r"] - d["twin"]).mean()), t)}
            out[(sid, market)] = {"live": live, "backtest": (get_param(f"strategies.{sid}.chance") or {}).get(market),
                                  "money": bool(get_param(f"strategies.{sid}.money")), "needed": MIN_TRADES}
    return out
