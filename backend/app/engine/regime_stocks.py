"""US stock market regime: breadth, uptrend ratio, index trend, distribution days, VIX, FTD."""
from __future__ import annotations

import math
from datetime import date

import pandas as pd

from app.config import get_param
from app.engine.regime_common import classify, component, trend_score, weighted
from app.indicators import clamp, lerp
from app.models import RegimeResult

DD_WINDOW = 25
DD_DROP = -0.002
DD_INVALIDATE = 0.05
DD_SCORE = {0: 100, 1: 100, 2: 100, 3: 80, 4: 60, 5: 40, 6: 20}


def distribution_days(bars: pd.DataFrame, window: int = DD_WINDOW) -> int:
    c, v = bars["close"], bars["volume"]
    ret = c.pct_change()
    is_dd = (ret <= DD_DROP) & (v > v.shift(1))
    recent = list(range(max(1, len(bars) - window), len(bars)))
    count = 0
    for i in recent:
        if not is_dd.iloc[i]:
            continue
        later = c.iloc[i + 1:]
        if len(later) and later.max() >= c.iloc[i] * (1 + DD_INVALIDATE):
            continue
        count += 1
    return count


def ftd_component(spy: pd.DataFrame) -> float:
    c, v = spy["close"], spy["volume"]
    high = c.iloc[-252:].max()
    if c.iloc[-1] >= high * 0.92:
        return 100.0
    window = c.iloc[-60:]
    low_pos = len(c) - len(window) + int(window.values.argmin())
    rally_low = c.iloc[low_pos]
    if (c.iloc[low_pos + 1:] < rally_low).any():
        return 0.0
    for i in range(low_pos + 4, len(c)):
        if c.iloc[i] >= c.iloc[i - 1] * 1.0125 and v.iloc[i] > v.iloc[i - 1]:
            if i >= len(c) - 25:
                return 70.0
    return 0.0


def _breadth(df: pd.DataFrame | None) -> tuple[float | None, str]:
    if df is None or df.empty or "Breadth_Index_8MA" not in df:
        return None, "Date breadth indisponibile"
    last = df.iloc[-1]
    b8, tr = float(last["Breadth_Index_8MA"]), int(last.get("Breadth_200MA_Trend", 0))
    trend_txt = {1: "în creștere", -1: "în scădere"}.get(tr, "plat")
    return clamp((b8 - 0.35) / 0.40 * 100 + 10 * tr), f"Breadth 8MA {b8:.2f}, trend 200MA {trend_txt}"


def _uptrend(df: pd.DataFrame | None) -> tuple[float | None, str]:
    if df is None or df.empty:
        return None, "Uptrend ratio indisponibil"
    last = df.iloc[-1]
    ma = last.get("ma_10")
    ma = float(ma) if ma is not None and not (isinstance(ma, float) and math.isnan(ma)) else float(last["ratio"])
    trend = str(last.get("trend", ""))
    adj = 10 if trend == "up" else -10 if trend == "down" else 0
    label = {"up": "în creștere", "down": "în scădere"}.get(trend, "neutru")
    return clamp((ma - 0.10) / 0.35 * 100 + adj), f"Acțiuni în uptrend {ma:.0%} (10MA), trend {label}"


def _vix(s: pd.Series | None) -> tuple[float | None, str]:
    if s is None or s.empty:
        return None, "VIX indisponibil"
    x = float(s.iloc[-1])
    if x <= 15:
        sc = 100.0
    elif x <= 20:
        sc = lerp(x, 15, 20, 100, 70)
    elif x <= 30:
        sc = lerp(x, 20, 30, 70, 20)
    elif x <= 35:
        sc = lerp(x, 30, 35, 20, 0)
    else:
        sc = 0.0
    return sc, f"VIX {x:.1f}"


def compute_stock_regime(
    breadth: pd.DataFrame | None,
    uptrend: pd.DataFrame | None,
    spy: pd.DataFrame | None,
    qqq: pd.DataFrame | None,
    vix: pd.Series | None,
    as_of: date,
) -> RegimeResult:
    w = get_param("regime.stocks.weights")
    comps: dict[str, dict] = {}

    br_sc, br_txt = _breadth(breadth)
    comps["breadth"] = component(br_sc, w["breadth"], br_txt)
    up_sc, up_txt = _uptrend(uptrend)
    comps["uptrend"] = component(up_sc, w["uptrend"], up_txt)

    trends = {n: trend_score(b) for n, b in (("SPY", spy), ("QQQ", qqq))}
    avail = {n: t for n, t in trends.items() if t is not None}
    tr = sum(avail.values()) / len(avail) if avail else None
    comps["trend"] = component(
        tr, w["trend"],
        ", ".join(f"{n} {t:.0f}/100" for n, t in avail.items()) or "Indici indisponibili",
    )

    idx = [b for b in (spy, qqq) if b is not None and len(b) > 30]
    if idx:
        dd = max(distribution_days(b) for b in idx)
        comps["distribution"] = component(DD_SCORE.get(dd, 0), w["distribution"],
                                          f"{dd} zile de distribuție în ultimele 25 de ședințe")
    else:
        comps["distribution"] = component(None, w["distribution"], "Indici indisponibili")

    vx, vx_txt = _vix(vix)
    comps["vix"] = component(vx, w["vix"], vx_txt)

    if spy is not None and len(spy) >= 60:
        f = ftd_component(spy)
        txt = {100.0: "Fără corecție (SPY la sub 8% de maxim)",
               70.0: "Follow-Through Day recent după corecție"}.get(f, "Corecție fără Follow-Through Day")
        comps["ftd"] = component(f, w["ftd"], txt)
    else:
        comps["ftd"] = component(None, w["ftd"], "SPY indisponibil")

    score, conf = weighted(comps, critical="trend")
    score = round(score, 1)
    zone, exposure, entries = classify(score, conf)
    return RegimeResult("stocks", as_of, score, zone, exposure, entries, conf, comps)
