"""Uncertainty ranges and structure warnings for one stored signal (pure; used by API and export)."""
from __future__ import annotations

import math
from datetime import date

import pandas as pd

from app.config import get_param
from app.engine.setups.base import clean


def wilson(wins: int, n: int, z: float = 1.96) -> tuple[float, float] | None:
    if n <= 0:
        return None
    p = wins / n
    den = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / den
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return round(max(0.0, centre - half), 4), round(min(1.0, centre + half), 4)


def expectancy_ci(rs: list[float]) -> tuple[float, float] | None:
    n = len(rs)
    if n < 5:
        return None
    mean = sum(rs) / n
    sd = math.sqrt(sum((r - mean) ** 2 for r in rs) / (n - 1))
    half = 1.96 * sd / math.sqrt(n)
    return round(mean - half, 3), round(mean + half, 3)


def _ci(o: dict | None) -> tuple[float, float] | None:
    if not o or not o.get("n") or o.get("win_rate") is None:
        return None
    return wilson(round(o["win_rate"] * o["n"]), o["n"])


def _fmt(x: float) -> str:
    return f"{x:,.2f}" if abs(x) >= 1 else f"{x:.6g}"


def insights(signal: dict, bars: pd.DataFrame | None) -> dict:
    sym = signal.get("odds_symbol") or {}
    rs = [c["r"] for c in sym.get("cases") or [] if c.get("r") is not None]
    warnings: list[dict] = []

    mc = sym.get("mc_target_first")
    states = [c.get("state") for c in sym.get("cases") or [] if c.get("state")]
    # Monte Carlo answers "target before stop" — only comparable with history under the fixed exit rule
    if mc is not None and len(states) >= 5 and (signal.get("exit_mode") or "fixed") == "fixed":
        hit = sum(1 for st in states if st == "target") / len(states)
        if abs(hit - mc) >= get_param("odds.mc_mismatch"):
            warnings.append({"code": "mc_mismatch", "text":
                             f"In history the target was hit first in {hit:.0%} of {len(states)} cases, but Monte "
                             f"Carlo on this symbol's own daily moves says {mc:.0%}. Treat the higher figure with "
                             f"caution — samples this small are noisy."})

    if bars is not None and not bars.empty:
        b = clean(bars)
        b = b[b.index <= pd.Timestamp(signal["signal_date"])]
        if not b.empty:
            lb = int(get_param("setups.lookback_52w", signal["market"]))
            hi = float(b["high"].iloc[-lb:].max())
            if signal.get("direction") != "short" and signal["target_2r"] > hi:
                warnings.append({"code": "target_above_52w_high", "text":
                                 f"The 2R target {_fmt(signal['target_2r'])} is above the 52-week high {_fmt(hi)} — "
                                 f"price has to break untested resistance to get there."})

    entry, stop = float(signal["entry"]), float(signal["stop"])
    if entry > 0:
        pct = abs(entry - stop) / entry * 100
        limit = float(get_param("plan.wide_stop_pct"))
        if pct > limit:
            warnings.append({"code": "wide_stop", "text":
                             f"Wide stop: {pct:.1f}% {'above' if signal.get('direction') == 'short' else 'below'} entry (above {limit:g}%). The position is small and the "
                             f"setup is loose; a gap can still cost more than 1R."})

    for f in ((signal.get("context") or {}).get("shelf") or [])[:1]:
        d = date.fromisoformat(f["filed"])
        warnings.append({"code": "shelf_registration", "text":
                         f"Shelf registration {f['form']} filed {d.strftime('%b')} {d.day} — the company can sell new "
                         "shares at any time (not a sale yet)."})
    return {"winrate_ci_symbol": _ci(sym), "winrate_ci_setup": _ci(signal.get("odds_setup")),
            "expectancy_ci_symbol": expectancy_ci(rs), "warnings": warnings}
