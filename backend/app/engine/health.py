"""Strategy health check and kill switch (design: docs/superpowers/specs/2026-12-12-upgrade-program-design.md, U4).

Signal strategies, per market: once a strategy has at least `min_trades` closed live-tracked trades, its new BUYs
wait if its live average R is below 0 AND below its backtest expectancy by more than 2 standard errors. Recomputed
every time — it lifts by itself when the live results recover. Portfolios only get a warning (see `portfolio_warning`).
"""
from __future__ import annotations

import math

MIN_TRADES = 30
Z = 2.0


def check(rs: list[float], backtest_r: float | None, min_trades: int = MIN_TRADES) -> dict:
    n = len(rs)
    if n < min_trades:
        return {"status": "too_early", "n": n, "live_r": round(sum(rs) / n, 4) if n else None, "backtest_r": backtest_r,
                "reason": None}
    mean = sum(rs) / n
    sd = math.sqrt(sum((r - mean) ** 2 for r in rs) / (n - 1)) if n > 1 else 0.0
    se = sd / math.sqrt(n) if n else 0.0
    paused = backtest_r is not None and mean < 0 and mean < backtest_r - Z * se

    def r(x: float) -> str:
        return f"{'+' if x >= 0 else '−'}{abs(x):.2f}R"
    reason = (f"Paused by the health check: live {r(mean)} per trade over {n} trades vs {r(backtest_r)} in the "
              f"backtest — more than 2 standard errors worse. New BUYs wait until live results recover.") if paused else None
    return {"status": "paused" if paused else "ok", "n": n, "live_r": round(mean, 4), "backtest_r": backtest_r,
            "se": round(se, 4), "reason": reason}


def portfolio_warning(live: dict, backtest_max_dd: float | None, min_days: int = 182) -> str | None:
    """After 6+ months live: behind the benchmark AND a deeper drawdown than the backtest's worst."""
    if live.get("days", 0) < min_days or backtest_max_dd is None or live.get("max_drawdown") is None:
        return None
    behind = (live.get("total_return") or 0) < (live.get("benchmark_return") or 0)
    if behind and live["max_drawdown"] < backtest_max_dd:
        return (f"Warning: behind its benchmark and its live drop ({live['max_drawdown'] * 100:.0f}%) is deeper than the "
                f"backtest's worst ({backtest_max_dd * 100:.0f}%). It may have stopped working — consider pausing it.")
    return None


CLOSED_STATES = ("target", "stop", "expired", "trail")


def signal_health(conn) -> dict[tuple[str, str], dict]:
    """The health check of every signal strategy in every market, from its closed live-tracked trades."""
    from app import db
    from app.config import get_param
    from app.engine.actions import STRATEGY_NAMES

    out = {}
    for sid in STRATEGY_NAMES:
        h = get_param(f"strategies.{sid}.health") or {}
        for market in ("stocks", "crypto"):
            rows = [r for r in db.closed_outcomes(conn, market=market, setup=sid)
                    if not r["vetoed"] and r["state"] in CLOSED_STATES and r["r"] is not None]
            res = check([float(r["r"]) for r in rows], (h.get("backtest_r") or {}).get(market))
            res["pause_on"] = bool(h.get("pause", True))
            out[(sid, market)] = res
    return out


def paused(conn) -> dict[tuple[str, str], str]:
    """(strategy, market) → the reason its new BUYs wait (only where the strategy's pause switch is on)."""
    return {k: v["reason"] for k, v in signal_health(conn).items() if v["status"] == "paused" and v["pause_on"]}


def worst_drops() -> dict[str, float]:
    """Portfolio key → the worst drop of its backtest. The part of the Core book kept in SPY falls as SPY did, the simple mix as it did since 1987."""
    from app.config import get_param

    mp, cb, ct = (get_param(f"strategies.{k}") for k in ("momentum_portfolio", "core_book", "crypto_trend"))
    kept, core = cb["market_pct"] / 100, cb["research"]
    core_drop = core["history"]["balanced_max_dd"] if cb["rules"] == "simple" else (1 - kept) * core["max_dd"] + kept * core["bh_max_dd"]
    return {"momentum_portfolio:stocks": mp["research"]["stocks"]["max_dd"], "momentum_portfolio:crypto": mp["research"]["crypto"]["max_dd"],
            "core_book": core_drop, "crypto_trend": ct["research"]["max_dd"]}


def portfolio_warnings(conn, store) -> dict[str, str]:
    """Portfolio key → its warning (6+ months live, behind and deeper than its backtest's worst drop)."""
    from app.engine.portfolio_track import track

    worst, out = worst_drops(), {}
    for key, live in track(conn, store).items():
        if (w := portfolio_warning(live, worst.get(key))) is not None:
            out[key] = w
    return out
