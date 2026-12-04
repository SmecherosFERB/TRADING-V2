"""Composite 0-100 signal score and status decision."""
from __future__ import annotations

from app.config import get_param
from app.indicators import clamp
from app.models import Candidate, Market, OddsResult, RegimeResult, Status


def blend_odds(symbol: OddsResult | None, setup: OddsResult | None, k: float) -> OddsResult | None:
    """Shrink a symbol's (usually small) history toward the setup's universe odds: w = n / (n + k)."""
    if setup is None or setup.win_rate is None or setup.n < get_param("odds.min_setup_cases"):
        return symbol if symbol is not None and symbol.n >= get_param("odds.min_cases") else None
    n = symbol.n if symbol is not None and symbol.win_rate is not None else 0
    w = n / (n + k) if n else 0.0

    def mix(a, b):
        return b if a is None or b is None else w * a + (1 - w) * b

    return OddsResult(n=setup.n, win_rate=mix(symbol.win_rate if n else None, setup.win_rate),
                      avg_r=mix(symbol.avg_r if n else None, setup.avg_r),
                      expectancy=mix(symbol.expectancy if n else None, setup.expectancy),
                      low_sample=False, not_triggered=setup.not_triggered, cases=[], bucket=setup.bucket)


def apply_gate(status: str, reasons: list[str], bucket_odds: OddsResult | None, market: Market | None = None
               ) -> tuple[str, list[str]]:
    """With odds.require_positive_bucket: no Confirmed when the setup lost money in today's market state."""
    if (status != "confirmed" or not get_param("odds.require_positive_bucket", market) or bucket_odds is None
            or bucket_odds.expectancy is None or bucket_odds.n < get_param("odds.min_setup_cases")
            or bucket_odds.expectancy > 0):
        return status, reasons
    return "watch", reasons + [f"This setup has lost money in this market state "
                               f"({bucket_odds.expectancy:+.2f}R over {bucket_odds.n} cases)"]


def pick_odds(symbol: OddsResult, setup: OddsResult | None, market: Market | None = None) -> OddsResult | None:
    if (k := get_param("odds.shrink_k", market)) and k > 0:
        return blend_odds(symbol, setup, k)
    if symbol is not None and symbol.n >= get_param("odds.min_cases"):
        return symbol
    if setup is not None and setup.n >= get_param("odds.min_setup_cases"):
        return setup
    return None


def score_signal(c: Candidate, rs_pct: float, odds: OddsResult | None, regime: RegimeResult,
                 market: Market, sentiment: float = 0.0, direction: str = "long") -> tuple[float, dict[str, float]]:
    """0–100 score. Shorts are mirrored: weak relative strength and a weak market score high; sentiment adds 0."""
    short = direction == "short"
    liq = get_param(f"scoring.liquidity.{market}")
    w = get_param("scoring.weights", market)
    hist = 0.0
    if odds is not None and odds.expectancy is not None:
        hist = clamp((odds.expectancy + 0.2) / 0.8, 0, 1) * w["history"]
    br = {
        "setup": c.quality * w["setup"],
        "relative_strength": clamp(1 - rs_pct if short else rs_pct, 0, 1) * w["relative_strength"],
        "history": hist,
        "liquidity": clamp((c.dollar_volume - liq["zero"]) / (liq["full"] - liq["zero"]), 0, 1) * w["liquidity"],
        "regime": (100 - regime.score if short else regime.score) / 100 * w["regime"],
        "sentiment": 0.0 if short else float(sentiment),
    }
    br = {k: round(v, 2) for k, v in br.items()}
    return round(sum(br.values()), 1), br


def base_action(status: str, score: float, odds: OddsResult | None, regime_entries: str,
                direction: str = "long") -> str:
    """BUY / SHORT for Confirmed; BUY ½ / SHORT ½ when only the reduced-entry regime held a signal back."""
    short = direction == "short"
    if status == "confirmed":
        return "short" if short else "buy"
    if status == "no_buy":
        return "skip"
    positive = odds is not None and odds.expectancy is not None and odds.expectancy > 0
    if score >= get_param("scoring.confirm_min_score") and positive and regime_entries == "reduced":
        return "short_half" if short else "buy_half"
    return "wait"


def decide_status(score: float, odds: OddsResult | None, regime: RegimeResult, vetoes: list[str],
                  direction: str = "long") -> tuple[Status | None, list[str]]:
    confirm = get_param("scoring.confirm_min_score")
    watch = get_param("scoring.watch_min_score")
    short = direction == "short"
    if vetoes:
        return "no_buy", list(vetoes)
    if regime.entries == "no" and not short:
        return "no_buy", ["Market regime does not allow new entries"]
    if odds is not None and odds.expectancy is not None and odds.expectancy <= 0:
        return "no_buy", [f"Negative history: expectancy {odds.expectancy:+.2f}R over {odds.n} cases"]
    positive = odds is not None and odds.expectancy is not None and odds.expectancy > 0
    best_regime = "no" if short else "yes"
    if score >= confirm and regime.entries == best_regime and positive:
        what = "weak market" if short else "supportive regime"
        return "confirmed", [f"Score {score:.0f}, {what}, positive history "
                             f"({odds.expectancy:+.2f}R over {odds.n} cases)"]
    if score >= watch:
        reasons = []
        if short and regime.entries == "yes":
            reasons.append("Market too strong for shorts")
        elif regime.entries != best_regime:
            reasons.append("Market regime allows only reduced entries")
        if odds is None:
            reasons.append("Historical sample too small to confirm")
        if score < confirm:
            reasons.append(f"Score {score:.0f} below the Confirmed threshold ({confirm})")
        return "watch", reasons or ["Worth watching"]
    return None, []
