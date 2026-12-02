"""Crypto market regime (port of claude-trading-skills crypto-regime-analyzer, simplified)."""
from __future__ import annotations

from datetime import date, timedelta

import pandas as pd

from app.config import get_param
from app.engine.regime_common import classify, component, trend_score, weighted
from app.indicators import clamp, lerp, sma
from app.models import RegimeResult


def alt_breadth_component(alts: dict[str, pd.DataFrame]) -> float | None:
    eligible = [b for b in alts.values() if b is not None and len(b) >= 200]
    if len(eligible) < 10:
        return None
    above = sum(1 for b in eligible if b["close"].iloc[-1] > sma(b["close"], 200).iloc[-1])
    return clamp((above / len(eligible) - 0.15) / 0.50 * 100)


def dominance_component(
    history: list[tuple[date, float]], btc_trend: float | None, as_of: date
) -> float | None:
    if len(history) < 2 or btc_trend is None:
        return None
    hist = sorted(history)
    target = as_of - timedelta(days=7)
    older = [h for h in hist if h[0] <= target]
    if not older:
        return None
    delta = hist[-1][1] - older[-1][1]
    direction = "flat" if abs(delta) < 0.5 else ("rising" if delta > 0 else "falling")
    if btc_trend >= 50:
        return {"falling": 80, "flat": 60, "rising": 50}[direction]
    return {"rising": 30, "flat": 25, "falling": 20}[direction]


def funding_component(rates: dict[str, float]) -> float | None:
    if not rates:
        return None
    r = sum(rates.values()) / len(rates)
    if r < 0:
        return 70.0
    if r <= 0.0001:
        return 100.0
    if r <= 0.0003:
        return lerp(r, 0.0001, 0.0003, 100, 50)
    if r <= 0.0005:
        return lerp(r, 0.0003, 0.0005, 50, 10)
    return 0.0


def drawdown_vol_component(btc: pd.DataFrame | None) -> tuple[float | None, str]:
    if btc is None or len(btc) < 60:
        return None, "BTC indisponibil"
    c = btc["close"]
    dd = 1 - c.iloc[-1] / c.iloc[-365:].max()
    if dd <= 0.10:
        sc = 100.0
    elif dd <= 0.30:
        sc = lerp(dd, 0.10, 0.30, 100, 40)
    elif dd <= 0.60:
        sc = lerp(dd, 0.30, 0.60, 40, 10)
    else:
        sc = 10.0
    rv = c.pct_change().rolling(30).std().dropna()
    hot = False
    if len(rv) >= 30:
        hist = rv.iloc[-365:]
        hot = bool(rv.iloc[-1] > hist.quantile(0.9) + 1e-12)
        if hot:
            sc -= 20
    txt = f"BTC la {dd:.0%} sub maximul pe 1 an" + (", volatilitate ridicată" if hot else "")
    return clamp(sc), txt


def momentum_component(all_bars: list[pd.DataFrame]) -> float | None:
    eligible = [b for b in all_bars if b is not None and len(b) > 30]
    if not eligible:
        return None
    pos = sum(1 for b in eligible if b["close"].iloc[-1] > b["close"].iloc[-31])
    return pos / len(eligible) * 100


def compute_crypto_regime(
    btc: pd.DataFrame | None,
    alts: dict[str, pd.DataFrame],
    dominance_history: list[tuple[date, float]],
    funding: dict[str, float],
    as_of: date,
) -> RegimeResult:
    w = get_param("regime.crypto.weights")
    bt = trend_score(btc)
    comps = {
        "btc_trend": component(bt, w["btc_trend"],
                               f"Trend BTC {bt:.0f}/100" if bt is not None else "BTC indisponibil"),
    }
    ab = alt_breadth_component(alts)
    comps["alt_breadth"] = component(ab, w["alt_breadth"],
                                     "Altcoins peste media de 200 de zile" if ab is not None
                                     else "Prea puține altcoins cu istoric suficient")
    dom = dominance_component(dominance_history, bt, as_of)
    last_dom = sorted(dominance_history)[-1][1] if dominance_history else None
    comps["dominance"] = component(dom, w["dominance"],
                                   f"Dominanță BTC {last_dom:.1f}%" if dom is not None and last_dom
                                   else "Istoric de dominanță insuficient (se acumulează zilnic)")
    fu = funding_component(funding)
    avg = sum(funding.values()) / len(funding) if funding else None
    comps["funding"] = component(fu, w["funding"],
                                 f"Funding mediu {avg * 100:.4f}% / 8h" if avg is not None
                                 else "Funding indisponibil")
    dv, dv_txt = drawdown_vol_component(btc)
    comps["drawdown_vol"] = component(dv, w["drawdown_vol"], dv_txt)
    mo = momentum_component([btc, *alts.values()])
    comps["momentum"] = component(mo, w["momentum"],
                                  f"{mo:.0f}% din monede pe plus în 30 de zile" if mo is not None
                                  else "Date insuficiente")
    score, conf = weighted(comps, critical="btc_trend")
    score = round(score, 1)
    zone, exposure, entries = classify(score, conf)
    return RegimeResult("crypto", as_of, score, zone, exposure, entries, conf, comps)
