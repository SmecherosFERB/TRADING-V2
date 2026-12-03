"""Composite 0-100 signal score and status decision."""
from __future__ import annotations

from app.config import get_param
from app.indicators import clamp
from app.models import Candidate, Market, OddsResult, RegimeResult, Status


def pick_odds(symbol: OddsResult, setup: OddsResult | None) -> OddsResult | None:
    if symbol is not None and symbol.n >= get_param("odds.min_cases"):
        return symbol
    if setup is not None and setup.n >= get_param("odds.min_setup_cases"):
        return setup
    return None


def score_signal(c: Candidate, rs_pct: float, odds: OddsResult | None, regime: RegimeResult,
                 market: Market, sentiment: float = 0.0) -> tuple[float, dict[str, float]]:
    liq = get_param(f"scoring.liquidity.{market}")
    w = get_param("scoring.weights")
    hist = 0.0
    if odds is not None and odds.expectancy is not None:
        hist = clamp((odds.expectancy + 0.2) / 0.8, 0, 1) * w["history"]
    br = {
        "setup": c.quality * w["setup"],
        "relative_strength": clamp(rs_pct, 0, 1) * w["relative_strength"],
        "history": hist,
        "liquidity": clamp((c.dollar_volume - liq["zero"]) / (liq["full"] - liq["zero"]), 0, 1) * w["liquidity"],
        "regime": regime.score / 100 * w["regime"],
        "sentiment": float(sentiment),
    }
    br = {k: round(v, 2) for k, v in br.items()}
    return round(sum(br.values()), 1), br


def base_action(status: str, score: float, odds: OddsResult | None, regime_entries: str) -> str:
    """BUY for Confirmed; BUY ½ when only the reduced-entry regime held a signal back (risk is already halved)."""
    if status == "confirmed":
        return "buy"
    if status == "no_buy":
        return "skip"
    positive = odds is not None and odds.expectancy is not None and odds.expectancy > 0
    if score >= get_param("scoring.confirm_min_score") and positive and regime_entries == "reduced":
        return "buy_half"
    return "wait"


def decide_status(score: float, odds: OddsResult | None, regime: RegimeResult, vetoes: list[str]
                  ) -> tuple[Status | None, list[str]]:
    confirm = get_param("scoring.confirm_min_score")
    watch = get_param("scoring.watch_min_score")
    if vetoes:
        return "no_buy", list(vetoes)
    if regime.entries == "no":
        return "no_buy", ["Market regime does not allow new entries"]
    if odds is not None and odds.expectancy is not None and odds.expectancy <= 0:
        return "no_buy", [f"Negative history: expectancy {odds.expectancy:+.2f}R over {odds.n} cases"]
    positive = odds is not None and odds.expectancy is not None and odds.expectancy > 0
    if score >= confirm and regime.entries == "yes" and positive:
        return "confirmed", [f"Score {score:.0f}, supportive regime, positive history "
                             f"({odds.expectancy:+.2f}R over {odds.n} cases)"]
    if score >= watch:
        reasons = []
        if regime.entries != "yes":
            reasons.append("Market regime allows only reduced entries")
        if odds is None:
            reasons.append("Historical sample too small to confirm")
        if score < confirm:
            reasons.append(f"Score {score:.0f} below the Confirmed threshold ({confirm})")
        return "watch", reasons or ["Worth watching"]
    return None, []
