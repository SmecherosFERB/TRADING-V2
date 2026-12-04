"""Shared domain types."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from typing import Literal

Market = Literal["stocks", "crypto"]
EntryType = Literal["next_open", "buy_stop"]
Status = Literal["confirmed", "watch", "no_buy"]
OutcomeState = Literal["pending", "open", "target", "stop", "expired", "not_triggered", "trail"]
MARKETS: tuple[Market, ...] = ("stocks", "crypto")


@dataclass(frozen=True)
class Candidate:
    symbol: str
    market: Market
    setup: str
    signal_date: date
    entry_type: EntryType
    entry_ref: float
    structure_low: float
    atr: float
    quality: float
    checks: dict[str, bool]
    dollar_volume: float
    direction: str = "long"  # "short": structure_low holds the structure HIGH the stop goes above


@dataclass
class TradeOutcome:
    state: OutcomeState
    entry_date: date | None = None
    entry_price: float | None = None
    exit_date: date | None = None
    exit_price: float | None = None
    r: float | None = None
    mfe_r: float | None = None
    mae_r: float | None = None
    bars_held: int = 0


@dataclass
class OddsResult:
    n: int
    win_rate: float | None
    avg_r: float | None
    expectancy: float | None
    low_sample: bool
    not_triggered: int = 0
    cases: list[dict] = field(default_factory=list)
    mc_target_first: float | None = None
    bucket: str | None = None  # universe stats: "all" | "bull" | "bear"


@dataclass
class RegimeResult:
    market: Market
    as_of: date
    score: float
    zone: str
    exposure_ceiling: float
    entries: Literal["yes", "reduced", "no"]
    confidence: Literal["high", "medium", "low"]
    components: dict[str, dict]


@dataclass
class TradePlan:
    entry: float
    stop: float
    target_2r: float
    target_3r: float
    qty: float
    risk_amount: float
    position_value: float


@dataclass
class Signal:
    candidate: Candidate
    plan: TradePlan
    odds_symbol: OddsResult
    odds_setup: OddsResult | None
    score: float
    breakdown: dict[str, float]
    status: Status
    reasons: list[str]
    context: dict | None = None
    vetoed: bool = False
    sizing: dict | None = None
    action: str | None = None
    exit_mode: str = "fixed"
    direction: str = "long"
    odds_used: OddsResult | None = None
