"""One yardstick for every candidate of the new-edges program (docs/superpowers/specs/2026-12-23-new-edges-program.md)."""
from __future__ import annotations

import math
from pathlib import Path

import pandas as pd

CUT = pd.Timestamp("2023-12-23")   # "recent" starts here, as in the other tests


def bill_returns(etfs: Path) -> pd.Series:
    """Daily T-bill return (BIL) spread over all calendar days, so 7-day markets earn the same per year."""
    c = pd.read_parquet(etfs / "stocks" / "BIL.parquet")["close"]
    c.index = pd.DatetimeIndex(c.index).tz_localize(None).normalize()
    growth = c.reindex(pd.date_range(c.index[0], c.index[-1])).interpolate()
    return growth.pct_change().fillna(0.0)


def stats(ret: pd.Series, rf: pd.Series, per_year: int) -> dict:
    ex = ret - rf.reindex(ret.index).fillna(0.0)
    eq = (1 + ret).cumprod()
    years = len(ret) / per_year
    sd = ex.std()
    sharpe = float(ex.mean() / sd * math.sqrt(per_year)) if sd > 0 else 0.0
    return {"sharpe": sharpe, "t": sharpe * math.sqrt(years), "cagr": float(eq.iloc[-1] ** (1 / years) - 1),
            "vol": float(ret.std() * math.sqrt(per_year)), "dd": float((eq / eq.cummax() - 1).min()), "years": years}


def parts(ret: pd.Series, rf: pd.Series, per_year: int) -> dict[str, dict]:
    return {"older": stats(ret[ret.index < CUT], rf, per_year), "recent": stats(ret[ret.index >= CUT], rf, per_year),
            "all": stats(ret, rf, per_year)}


def rule1(x1: dict, x2: dict, min_t: float = 3.0) -> dict[str, bool]:
    return {"older ≥ .5": x1["older"]["sharpe"] >= 0.5, "recent ≥ .5": x1["recent"]["sharpe"] >= 0.5,
            "×2 older ≥ .3": x2["older"]["sharpe"] >= 0.3, "×2 recent ≥ .3": x2["recent"]["sharpe"] >= 0.3,
            f"t ≥ {min_t:g}": x1["all"]["t"] >= min_t}


def line(name: str, p: dict) -> str:
    a = p["all"]
    return (f"{name:28s} Sharpe older {p['older']['sharpe']:5.2f} recent {p['recent']['sharpe']:5.2f} all {a['sharpe']:5.2f} (t {a['t']:4.1f}) | "
            f"a year {a['cagr'] * 100:+6.1f}% recent {p['recent']['cagr'] * 100:+6.1f}% | vol {a['vol'] * 100:4.0f}% | worst drop {a['dd'] * 100:6.1f}%")
