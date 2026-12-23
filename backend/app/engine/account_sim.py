"""The whole account in one simulation (design: docs/superpowers/specs/2026-12-12-upgrade-program-design.md, U2).

- Portfolio sleeves: daily returns at their capital share, re-set to that share of the whole account at each month
  end (the app sizes portfolios from the capital setting).
- Signal trades: taken on their signal day in signal order, at most `max_positions` per strategy and one per symbol,
  each risking `risk_pct` of the account; the position ties up risk ÷ stop distance of cash (at most
  `max_position_pct` of the account) and is cut to the free cash, or skipped under a quarter of its size (U1).
  Profit or loss (R × the money risked) is booked when the trade exits — open trades are not marked to market, so
  the signals' swings between entry and exit don't show in the curve.
- Uninvested cash earns nothing.
"""
from __future__ import annotations

import random

import pandas as pd

MIN_FRACTION = 0.25


def simulate_account(sleeves: dict[str, tuple[pd.Series, float]], trades: list[dict], index: pd.DatetimeIndex,
                     risk_pct: float = 0.005, max_positions: int = 4, max_open_risk_pct: float = 0.025,
                     max_position_pct: float = 0.25, cash_check: bool = True, crypto_cap: float | None = None,
                     crypto_reserved: float = 0.0, seed: int | None = None) -> dict:
    """`sleeves`: name → (daily returns on `index`, target share). `trades`: dicts with symbol, setup, signal_date,
    exit_date (dates), r and risk_frac (stop distance ÷ entry). Starts with 1.0.

    Same-day signals compete for the free cash. Without a `seed` they are taken alphabetically; with one, in a random
    order that depends only on the seed and the trade, so two variants run with the same seed meet the same luck."""
    index = pd.DatetimeIndex(index)
    rets = {k: r.reindex(index).fillna(0.0) for k, (r, _) in sleeves.items()}
    weights = {k: w for k, (_, w) in sleeves.items()}
    value = {k: w for k, w in weights.items()}
    cash = 1.0 - sum(weights.values())
    by_day: dict = {}
    def order(x: dict) -> tuple:
        name = (x["symbol"], x.get("setup", ""))
        return (x["signal_date"], *name) if seed is None else (
            x["signal_date"], random.Random(f"{seed}|{x['signal_date']}|{name}").random(), *name)

    for t in sorted(trades, key=order):
        by_day.setdefault(pd.Timestamp(t["signal_date"]), []).append(t)
    open_: list[dict] = []
    taken: list[dict] = []
    skipped_cash = skipped_cap = 0
    equity, sleeve_hist = [], {k: [] for k in sleeves}
    signal_pnl = []
    months = pd.Series(index, index=index).groupby(index.to_period("M")).max()
    month_ends = set(months)
    pending = sorted(by_day)
    pi = 0
    for d in index:
        for k in value:
            value[k] *= 1 + float(rets[k].loc[d])
        booked = 0.0
        for o in [o for o in open_ if pd.Timestamp(o["exit_date"]) <= d]:
            booked += o["r"] * o["risk_money"]
            open_.remove(o)
        cash += booked
        signal_pnl.append(booked)
        while pi < len(pending) and pending[pi] <= d:   # signals on days not in the index are taken the next day
            for t in by_day[pending[pi]]:
                total = cash + sum(value.values())
                mine = [o for o in open_ if o.get("setup") == t.get("setup")]
                if any(o["symbol"] == t["symbol"] for o in open_) or len(mine) >= max_positions:
                    continue
                if sum(o["risk_pct"] for o in mine) + risk_pct > max_open_risk_pct + 1e-12:
                    continue
                rf = t.get("risk_frac") or 0.0
                full_value = min(risk_pct * total / rf if rf > 0 else max_position_pct * total, max_position_pct * total)
                size = 1.0
                if cash_check:
                    free = cash - sum(o["value"] for o in open_)
                    if full_value > free:
                        size = max(0.0, free) / full_value if full_value > 0 else 0.0
                        if size < MIN_FRACTION:
                            skipped_cash += 1
                            continue
                if crypto_cap is not None and t.get("market") == "crypto":
                    # correlated risk (2026-12-23, G2): crypto signals + crypto portfolios stay under the cap
                    room = crypto_cap * total - crypto_reserved * total - sum(
                        o["value"] for o in open_ if o.get("market") == "crypto")
                    if full_value * size > room:
                        size = max(0.0, room) / full_value if full_value > 0 else 0.0
                        if size < MIN_FRACTION:
                            skipped_cap += 1
                            continue
                row = {**t, "size": size, "risk_pct": risk_pct * size, "risk_money": risk_pct * total * size,
                       "value": full_value * size, "entered": d}
                open_.append(row)
                taken.append(row)
            pi += 1
        total = cash + sum(value.values())
        if d in month_ends and weights:
            for k, w in weights.items():
                value[k] = w * total
            cash = total - sum(value.values())
        equity.append(total)
        for k in value:
            sleeve_hist[k].append(value[k])
    return {"equity": pd.Series(equity, index=index), "taken": taken, "skipped_cash": skipped_cash,
            "skipped_crypto_cap": skipped_cap,
            "sleeves": {k: pd.Series(v, index=index) for k, v in sleeve_hist.items()},
            "signal_pnl": pd.Series(signal_pnl, index=index)}
