"""The whole account in one simulation, valued at every close.

Design: specs/2026-12-12-upgrade-program-design.md (U2); valued daily since specs/2026-12-23-new-edges-program.md.
- Portfolio sleeves: daily returns at their capital share, re-set to that share of the account at each month end (the
  app sizes portfolios from the capital setting).
- Signal trades: taken on their signal day, at most `max_positions` per strategy and one per symbol, each risking
  `risk_pct` of the account. A position ties up risk ÷ stop distance of cash (at most `max_position_pct` of the
  account), is cut to the free cash, and skipped under a quarter of its size (U1). While it is open its value moves
  with the price every day; at the exit its result (R × the money risked) is booked.
- Uninvested cash earns nothing, or what `idle` says (the idle-cash holding, new-edges program round 2).
"""
from __future__ import annotations

import random
from bisect import bisect_right
from dataclasses import dataclass

import pandas as pd

MIN_FRACTION = 0.25


@dataclass(frozen=True)
class Idle:
    """Where free cash is kept: its daily return, and what moving an amount in or out costs."""
    returns: pd.Series
    cost: float = 0.0


def _queue(trades: list[dict], seed: int | None) -> dict[pd.Timestamp, list[dict]]:
    """Trades by signal day. Same-day signals compete for the free cash: alphabetical without a seed, otherwise in a
    random order that depends only on the seed and the trade, so two variants with the same seed meet the same luck."""
    def order(x: dict) -> tuple:
        name = (x["symbol"], x.get("setup", ""))
        luck = 0.0 if seed is None else random.Random(f"{seed}|{x['signal_date']}|{name}").random()
        return (x["signal_date"], luck, *name)

    out: dict = {}
    for t in sorted(trades, key=order):
        out.setdefault(pd.Timestamp(t["signal_date"]), []).append(t)
    return out


class Position:
    """One open signal trade."""

    def __init__(self, trade: dict, money: float, value: float, risk: float):
        self.trade, self.money, self.value, self.risk = trade, money, value, risk
        self.exit = pd.Timestamp(trade["exit_date"])
        marks = trade.get("marks") or []
        self.days, self.r = [d for d, _ in marks], [r for _, r in marks]

    def profit(self, day: pd.Timestamp) -> float:
        """Open profit in money at the newest close up to `day` (0 before the entry)."""
        i = bisect_right(self.days, day)
        return self.r[i - 1] * self.money if i else 0.0


def simulate_account(sleeves: dict[str, tuple[pd.Series, float]], trades: list[dict], index: pd.DatetimeIndex,
                     risk_pct: float = 0.005, max_positions: int = 4, max_open_risk_pct: float = 0.025,
                     max_position_pct: float = 0.25, cash_check: bool = True, crypto_cap: float | None = None,
                     crypto_reserved: float = 0.0, seed: int | None = None, idle: Idle | None = None) -> dict:
    """`sleeves`: name → (daily returns on `index`, target share). `trades`: dicts with symbol, setup, signal_date,
    exit_date (dates), r, risk_frac (stop distance ÷ entry) and `marks` [(day, value in R)]. Starts with 1.0."""
    index = pd.DatetimeIndex(index)
    rets = {k: r.reindex(index).fillna(0.0).to_numpy() for k, (r, _) in sleeves.items()}
    weights = {k: w for k, (_, w) in sleeves.items()}
    value = dict(weights)
    cash = 1.0 - sum(weights.values())
    queue = _queue(trades, seed)
    pending, at = sorted(queue), 0
    month_ends = set(pd.Series(index, index=index).groupby(index.to_period("M")).max())
    open_: list[Position] = []
    taken: list[dict] = []
    skipped = {"cash": 0, "cap": 0}
    equity, booked_by_day, history = [], [], {k: [] for k in sleeves}
    earns = None if idle is None else idle.returns.reindex(index).fillna(0.0).to_numpy()
    parked = 0.0

    def size_of(t: dict, total: float) -> float:
        """Share of the full position that fits (0 = skip)."""
        mine = [p for p in open_ if p.trade.get("setup") == t.get("setup")]
        if any(p.trade["symbol"] == t["symbol"] for p in open_) or len(mine) >= max_positions:
            return 0.0
        if sum(p.risk for p in mine) + risk_pct > max_open_risk_pct + 1e-12:
            return 0.0
        full, size = full_value(t, total), 1.0
        rooms = []
        if cash_check:
            rooms.append(("cash", cash - sum(p.value for p in open_)))
        if crypto_cap is not None and t.get("market") == "crypto":   # coins move together (2026-12-23, G2)
            rooms.append(("cap", (crypto_cap - crypto_reserved) * total - sum(
                p.value for p in open_ if p.trade.get("market") == "crypto")))
        for why, room in rooms:
            if full * size > room:
                size = max(0.0, room) / full if full > 0 else 0.0
                if size < MIN_FRACTION:
                    skipped[why] += 1
                    return 0.0
        return size

    def full_value(t: dict, total: float) -> float:
        rf = t.get("risk_frac") or 0.0
        return min(risk_pct * total / rf, max_position_pct * total) if rf > 0 else max_position_pct * total

    for i, d in enumerate(index):
        for k in value:
            value[k] *= 1 + float(rets[k][i])
        if earns is not None:
            cash += parked * float(earns[i])
            parked *= 1 + float(earns[i])
        closed = [p for p in open_ if p.exit <= d]
        booked = sum(p.trade["r"] * p.money for p in closed)
        open_ = [p for p in open_ if p.exit > d]
        cash += booked
        booked_by_day.append(booked)
        while at < len(pending) and pending[at] <= d:   # signals on days not in the index are taken the next day
            for t in queue[pending[at]]:
                total = cash + sum(value.values()) + sum(p.profit(d) for p in open_)
                if (size := size_of(t, total)) > 0:
                    full = full_value(t, total)
                    p = Position(t, risk_pct * total * size, full * size, risk_pct * size)
                    open_.append(p)
                    taken.append({**t, "size": size, "risk_pct": p.risk, "risk_money": p.money, "value": p.value, "entered": d})
            at += 1
        total = cash + sum(value.values()) + sum(p.profit(d) for p in open_)
        if d in month_ends and weights:
            for k, w in weights.items():
                value[k] = w * total
            cash = total - sum(value.values()) - sum(p.profit(d) for p in open_)
        if earns is not None:
            free = max(0.0, cash - sum(p.value for p in open_))
            moved = abs(free - parked) * idle.cost
            cash, total, parked = cash - moved, total - moved, max(0.0, free - moved)
        equity.append(total)
        for k in value:
            history[k].append(value[k])
    return {"equity": pd.Series(equity, index=index), "taken": taken, "skipped_cash": skipped["cash"],
            "skipped_crypto_cap": skipped["cap"],
            "sleeves": {k: pd.Series(v, index=index) for k, v in history.items()},
            "signal_pnl": pd.Series(booked_by_day, index=index)}
