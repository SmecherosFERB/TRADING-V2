"""Shared regime helpers: zone classification, weighting, index trend score."""
from __future__ import annotations

import pandas as pd

from app.indicators import clamp, sma


def classify(score: float, confidence: str) -> tuple[str, float, str]:
    if score >= 65:
        zone = "Risk-on"
    elif score >= 45:
        zone = "Neutral"
    elif score >= 30:
        zone = "Cautious"
    else:
        zone = "Risk-off"
    exposure = round(clamp((score - 25) * 1.6), 1)
    if score >= 55:
        entries = "yes"
    elif score >= 40:
        entries = "reduced"
    else:
        entries = "no"
    if confidence == "low" and entries == "yes":
        entries = "reduced"
    return zone, exposure, entries


def weighted(components: dict[str, dict], critical: str = "trend") -> tuple[float, str]:
    avail = {k: c for k, c in components.items() if c.get("score") is not None}
    missing = len(components) - len(avail)
    total_w = sum(c["weight"] for c in avail.values())
    score = sum(c["score"] * c["weight"] for c in avail.values()) / total_w if total_w else 0.0
    if critical not in avail or missing >= 2:
        conf = "low"
    elif missing == 1:
        conf = "medium"
    else:
        conf = "high"
    return score, conf


def trend_score(bars: pd.DataFrame | None) -> float | None:
    """4 x 25 points: close>SMA50, close>SMA200, SMA50>SMA200, SMA200 rising over 20 bars."""
    if bars is None or len(bars) < 220:
        return None
    c = bars["close"]
    s50, s200 = sma(c, 50), sma(c, 200)
    last = c.iloc[-1]
    pts = [last > s50.iloc[-1], last > s200.iloc[-1], s50.iloc[-1] > s200.iloc[-1],
           s200.iloc[-1] > s200.iloc[-21]]
    return 25.0 * sum(bool(p) for p in pts)


def component(score: float | None, weight: float, detail: str) -> dict:
    return {"score": None if score is None else round(float(score), 1), "weight": weight,
            "detail": detail}
