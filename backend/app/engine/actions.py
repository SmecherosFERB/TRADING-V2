"""What to do with a signal now: BUY / BUY ½ / WAIT / SKIP / EXPIRED, after portfolio risk limits.

Applied when signals are read, because positions are opened and closed between runs. Limits are allocated in score
order, so following every instruction can never exceed them.
"""
from __future__ import annotations

import math

from app.config import get_param
from app.engine.plan import resize

DERIVED = {"confirmed": "buy", "watch": "wait", "no_buy": "skip"}
LIVE_STATES = (None, "pending")
MIN_FRACTION = 0.25  # a BUY resized below a quarter of its normal size becomes WAIT


def open_risk(positions: list[dict]) -> float:
    """Money lost if every stop is hit now: (entry − stop) for longs, (stop − entry) for shorts, never below 0."""
    def one(p: dict) -> float:
        diff = float(p["entry"]) - float(p["stop"])
        return max(0.0, -diff if p.get("direction") == "short" else diff) * float(p["qty"])
    return round(sum(one(p) for p in positions), 2)


def sector_of(market: str, sector: str | None) -> str | None:
    return "Crypto" if market == "crypto" else (sector or None)


def _floor_qty(qty: float, market: str) -> float:
    return math.floor(qty) if market == "stocks" else math.floor(qty * 1e6) / 1e6


def _rank(s: dict) -> tuple:
    """Highest score first; equal scores → better historical expectancy, then the older signal (lower id)."""
    exp = (s.get("odds_used") or {}).get("expectancy")
    return (-(s.get("score") or 0), -(exp if exp is not None else -1e9), s.get("id") or 0)


def apply_limits(signals: list[dict], positions: list[dict], settings: dict,
                 after: list[dict] | None = None) -> list[dict]:
    """`after`: signals allocated only once `signals` have been (e.g. an older signal opened on its own page must
    not take budget from today's BUYs)."""
    lim = get_param("risk")
    capital = float(settings["capital"])
    budget = capital * float(lim["max_open_risk_pct"]) / 100
    already_open = used = open_risk(positions)
    held = {(p["market"], p["symbol"]) for p in positions}
    buying: set[tuple[str, str]] = set()
    count = len(positions)
    by_sector: dict[str, int] = {}
    for p in positions:
        if (sec := sector_of(p["market"], p.get("sector"))) is not None:
            by_sector[sec] = by_sector.get(sec, 0) + 1
    result: dict[int, dict] = {}
    order = sorted(signals, key=_rank) + sorted(after or [], key=_rank)
    for s in order:
        base = s.get("action") or DERIVED.get(s["status"], "skip")
        now = resize(s, settings)
        res = {"action": base, "qty": now["qty"], "risk_amount": now["risk_amount"], "reasons": []}
        state = (s.get("outcome") or {}).get("state")
        if base in ("buy", "buy_half", "short", "short_half", "wait") and state not in LIVE_STATES:
            res = {"action": "expired", "qty": 0, "risk_amount": 0.0,
                   "reasons": ["The buy order is no longer valid (triggered or expired)"]}
        elif base in ("buy", "buy_half", "short", "short_half"):
            sec = sector_of(s["market"], (s.get("context") or {}).get("sector"))
            wait = None
            if (s["market"], s["symbol"]) in held:
                wait = f"Already holding {s['symbol']}"
            elif not now["qty"]:
                wait = "Size rounds to 0 shares at your capital and risk settings"
            elif (s["market"], s["symbol"]) in buying:
                wait = f"Already buying {s['symbol']} from a higher-scored setup"
            elif count >= lim["max_positions"]:
                wait = f"{count} of {lim['max_positions']} positions open"
            elif sec is not None and by_sector.get(sec, 0) >= lim["max_per_sector"]:
                wait = f"{by_sector[sec]} of {lim['max_per_sector']} positions in {sec}"
            else:
                per_unit = abs(float(s["entry"]) - float(s["stop"]))
                remaining = max(0.0, budget - used)
                if res["risk_amount"] > remaining and per_unit > 0:
                    qty = _floor_qty(remaining / per_unit, s["market"])
                    if qty < MIN_FRACTION * now["qty"]:
                        reserved = used - already_open
                        wait = (f"Portfolio limit: {already_open / capital * 100:.1f}% of "
                                f"{lim['max_open_risk_pct']:g}% risk already open"
                                + (f" + {reserved / capital * 100:.1f}% reserved for higher-ranked BUYs today"
                                   if reserved > 0 else ""))
                    else:
                        res.update(qty=qty, risk_amount=round(qty * per_unit, 2),
                                   reasons=[f"Size resized to fit the portfolio risk limit "
                                            f"({lim['max_open_risk_pct']:g}% of capital)"])
            if wait:
                res = {"action": "wait", "qty": 0, "risk_amount": 0.0, "reasons": [wait]}
            else:
                used += res["risk_amount"]
                count += 1
                buying.add((s["market"], s["symbol"]))
                if sec is not None:
                    by_sector[sec] = by_sector.get(sec, 0) + 1
        elif base == "wait":
            reasons = list(s.get("reasons") or [])
            # the reduced-entry regime alone would give BUY ½, so it is never the blocking reason of a WAIT
            res["reasons"] = [r for r in reasons if not r.startswith("Market regime allows only reduced")] or reasons
        result[s["id"]] = res
    return [{**s, "action_now": result[s["id"]]} for s in [*signals, *(after or [])]]
