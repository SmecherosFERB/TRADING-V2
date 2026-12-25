"""What to do with a signal now: BUY / BUY ½ / WAIT / SKIP / EXPIRED, after portfolio risk limits.

Applied when signals are read, because positions are opened and closed between runs. Limits are allocated in score
order, so following every instruction can never exceed them.
"""
from __future__ import annotations

from datetime import date, datetime
from zoneinfo import ZoneInfo

from app.config import get_param, strategy_scope
from app.engine.corebook.book import COIN_SHARE
from app.engine.earnings_guard import earnings_check
from app.engine.plan import floor_qty, resize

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


def _rank(s: dict) -> tuple:
    """Highest score first; equal scores → better historical expectancy, then the older signal (lower id)."""
    exp = (s.get("odds_used") or {}).get("expectancy")
    return (-(s.get("score") or 0), -(exp if exp is not None else -1e9), s.get("id") or 0)


STRATEGY_NAMES = {"pullback": "Trend pullback", "high52": "52-week high", "momentum_burst": "Momentum burst"}


def strategy_of(setup: str | None) -> str | None:
    """The signal strategy a setup belongs to (it has its own limits), or None: general limits (old signals of removed
    setups, positions entered by hand)."""
    return setup if setup in STRATEGY_NAMES else None


def portfolio_reserve_pct() -> float:
    """The capital shares (%) of the portfolio strategies that are on: their money is not free for signal BUYs."""
    mp = get_param("strategies.momentum_portfolio")
    pct = 0.0
    if mp["enabled"]:
        pct += sum(float(mp[m]["capital_pct"]) for m in ("stocks", "crypto") if mp["markets"].get(m, True))
    for sid in ("core_book", "crypto_trend"):
        if get_param(f"strategies.{sid}.enabled"):
            pct += float(get_param(f"strategies.{sid}.capital_pct"))
    return pct


def crypto_portfolio_pct() -> float:
    """The capital shares (%) the portfolios that are on hold in crypto: crypto momentum, the fast crypto trend, and the
    Core book's usual share of coins (design 2026-12-23, G2)."""
    mp = get_param("strategies.momentum_portfolio")
    pct = float(mp["crypto"]["capital_pct"]) if mp["enabled"] and mp["markets"].get("crypto", True) else 0.0
    if get_param("strategies.crypto_trend.enabled"):
        pct += float(get_param("strategies.crypto_trend.capital_pct"))
    if get_param("strategies.core_book.enabled") and get_param("strategies.core_book.rules") != "simple":
        pct += float(get_param("strategies.core_book.capital_pct")) * COIN_SHARE
    return pct


def free_cash(positions: list[dict], capital: float) -> float:
    """Capital − the portfolios' shares (if they count) − the value of open long positions (design 2026-12-12, U1)."""
    reserve = capital * portfolio_reserve_pct() / 100 if get_param("account.reserve_portfolios") else 0.0
    held = sum(float(p["entry"]) * float(p["qty"]) for p in positions if p.get("direction") != "short")
    return capital - reserve - held


def watch_only(key: str | None) -> str | None:
    """Why a strategy's signals get no money (its "Put money on it" switch is off), or None."""
    if key is None or get_param(f"strategies.{key}.money"):
        return None
    return (f"Watch only: {STRATEGY_NAMES[key]} has not beaten random picks bought on the same day, so the app puts no money "
            f"on it. It is still tracked. (Admin → Strategies → Put money on it)")


class _Book:
    """One strategy's own budget: only its own open positions and today's BUYs count."""

    def __init__(self, key: str | None, positions: list[dict], capital: float):
        with strategy_scope(key):
            self.lim = get_param("risk")
        self.label = STRATEGY_NAMES.get(key or "", "")
        mine = [p for p in positions if strategy_of(p.get("setup")) == key]
        self.capital = capital
        self.budget = capital * float(self.lim["max_open_risk_pct"]) / 100
        self.already_open = self.used = open_risk(mine)
        self.count = len(mine)
        self.by_sector: dict[str, int] = {}
        for p in mine:
            if (sec := sector_of(p["market"], p.get("sector"))) is not None:
                self.by_sector[sec] = self.by_sector.get(sec, 0) + 1

    def name(self, what: str) -> str:
        return f"{self.label} {what}" if self.label else what


def apply_limits(signals: list[dict], positions: list[dict], settings: dict,
                 after: list[dict] | None = None, today: date | None = None,
                 paused: dict[tuple[str, str], str] | None = None) -> list[dict]:
    """`after`: signals allocated only once `signals` have been (e.g. an older signal opened on its own page must
    not take budget from today's BUYs). Every signal strategy has its own limits (design 2026-12-10); a stock is
    never bought twice, whichever strategy holds it. Strategies without money (`watch_only`) never get a BUY."""
    capital = float(settings["capital"])
    today = today or datetime.now(ZoneInfo("America/New_York")).date()
    cash_on = bool(get_param("account.cash_check"))
    cash = free_cash(positions, capital) if cash_on else float("inf")
    reserve_pct = portfolio_reserve_pct() if get_param("account.reserve_portfolios") else 0.0
    held_value = sum(float(p["entry"]) * float(p["qty"]) for p in positions if p.get("direction") != "short")
    cap_on = bool(get_param("account.crypto_cap"))
    crypto_room = (capital * (float(get_param("account.crypto_cap_pct")) - crypto_portfolio_pct()) / 100
                   - sum(float(p["entry"]) * float(p["qty"]) for p in positions if p["market"] == "crypto")) if cap_on else float("inf")
    books: dict[str | None, _Book] = {}
    held = {(p["market"], p["symbol"]) for p in positions}
    buying: set[tuple[str, str]] = set()
    result: dict[int, dict] = {}
    order = sorted(signals, key=_rank) + sorted(after or [], key=_rank)
    for s in order:
        key = strategy_of(s.get("setup"))
        bk = books.get(key) or books.setdefault(key, _Book(key, positions, capital))
        lim = bk.lim
        base = s.get("action") or DERIVED.get(s["status"], "skip")
        with strategy_scope(key):
            now = resize(s, settings)
            guard = earnings_check(s, today) if base in ("buy", "buy_half", "short", "short_half", "wait") else None
        note = []
        if guard and guard[0] == "half":  # earnings while the trade is likely open: half the size
            per_unit = abs(float(s["entry"]) - float(s["stop"]))
            qty = floor_qty(now["qty"] / 2, s["market"])
            now = {**now, "qty": qty, "risk_amount": round(qty * per_unit, 2)}
            base = {"buy": "buy_half", "short": "short_half"}.get(base, base)
            note = [guard[1]]
        res = {"action": base, "qty": now["qty"], "risk_amount": now["risk_amount"], "reasons": list(note)}
        state = (s.get("outcome") or {}).get("state")
        if base in ("buy", "buy_half", "short", "short_half", "wait") and state not in LIVE_STATES:
            res = {"action": "expired", "qty": 0, "risk_amount": 0.0,
                   "reasons": ["The buy order is no longer valid (triggered or expired)"]}
        elif guard and guard[0] == "skip":
            res = {"action": "skip", "qty": 0, "risk_amount": 0.0, "reasons": [guard[1]]}
        elif base in ("buy", "buy_half", "short", "short_half") and (why := watch_only(key)):
            res = {"action": "wait", "qty": 0, "risk_amount": 0.0, "reasons": [why]}
        elif paused and (key, s["market"]) in paused and base in ("buy", "buy_half", "short", "short_half"):
            res = {"action": "wait", "qty": 0, "risk_amount": 0.0, "reasons": [paused[(key, s["market"])]]}
        elif base in ("buy", "buy_half", "short", "short_half"):
            sec = sector_of(s["market"], (s.get("context") or {}).get("sector"))
            wait = None
            if (s["market"], s["symbol"]) in held:
                wait = f"Already holding {s['symbol']}"
            elif not now["qty"]:
                wait = "Size rounds to 0 shares at your capital and risk settings"
                if s["market"] == "stocks" and not get_param("account.fractional_shares"):
                    wait += " (if your broker sells parts of a share, turn on Fractional shares in Settings)"
            elif (s["market"], s["symbol"]) in buying:
                wait = f"Already buying {s['symbol']} from a higher-scored setup"
            elif bk.count >= lim["max_positions"]:
                wait = f"{bk.count} of {lim['max_positions']} {bk.name('positions')} open"
            elif sec is not None and bk.by_sector.get(sec, 0) >= lim["max_per_sector"]:
                wait = f"{bk.by_sector[sec]} of {lim['max_per_sector']} {bk.name('positions')} in {sec}"
            else:
                per_unit = abs(float(s["entry"]) - float(s["stop"]))
                remaining = max(0.0, bk.budget - bk.used)
                if res["risk_amount"] > remaining and per_unit > 0:
                    qty = floor_qty(remaining / per_unit, s["market"])
                    if qty < MIN_FRACTION * now["qty"]:
                        reserved = bk.used - bk.already_open
                        wait = (f"{bk.label + ' limit' if bk.label else 'Portfolio limit'}: "
                                f"{bk.already_open / capital * 100:.1f}% of {lim['max_open_risk_pct']:g}% risk already open"
                                + (f" + {reserved / capital * 100:.1f}% reserved for higher-ranked BUYs today"
                                   if reserved > 0 else ""))
                    else:
                        res.update(qty=qty, risk_amount=round(qty * per_unit, 2),
                                   reasons=note + [f"Size resized to fit the {bk.name('risk limit') if bk.label else 'portfolio risk limit'} "
                                            f"({lim['max_open_risk_pct']:g}% of capital)"])
            long_ = base in ("buy", "buy_half")
            if not wait and long_ and cash_on and res["qty"] * float(s["entry"]) > cash:
                per_unit = abs(float(s["entry"]) - float(s["stop"]))
                qty = floor_qty(max(0.0, cash) / float(s["entry"]), s["market"])
                if qty < MIN_FRACTION * now["qty"] or qty <= 0:
                    wait = (f"Not enough free cash: ${max(0.0, cash):,.0f} left of ${capital:,.0f} "
                            f"(portfolios {reserve_pct:g}% of capital, open positions ${held_value:,.0f}, "
                            f"higher-ranked BUYs today)")
                else:
                    res.update(qty=qty, risk_amount=round(qty * per_unit, 2),
                               reasons=res["reasons"] + [f"Size cut to the free cash (${cash:,.0f} left after the "
                                                         f"portfolios and open positions)"])
            if not wait and cap_on and s["market"] == "crypto" and res["qty"] * float(s["entry"]) > crypto_room:
                per_unit = abs(float(s["entry"]) - float(s["stop"]))
                qty = floor_qty(max(0.0, crypto_room) / float(s["entry"]), s["market"])
                if qty < MIN_FRACTION * now["qty"] or qty <= 0:
                    wait = (f"Crypto cap: ${max(0.0, crypto_room):,.0f} of room left — crypto signals and crypto portfolios "
                            f"together stay under {get_param('account.crypto_cap_pct'):g}% of capital, since coins move "
                            f"together with Bitcoin")
                else:
                    res.update(qty=qty, risk_amount=round(qty * per_unit, 2),
                               reasons=res["reasons"] + [f"Size cut to the crypto cap (${crypto_room:,.0f} of room left)"])
            if wait:
                res = {"action": "wait", "qty": 0, "risk_amount": 0.0, "reasons": [wait]}
            else:
                if s["market"] == "crypto":
                    crypto_room -= res["qty"] * float(s["entry"])
                if long_:
                    cash -= res["qty"] * float(s["entry"])
                bk.used += res["risk_amount"]
                bk.count += 1
                buying.add((s["market"], s["symbol"]))
                if sec is not None:
                    bk.by_sector[sec] = bk.by_sector.get(sec, 0) + 1
        elif base == "wait":
            reasons = list(s.get("reasons") or [])
            # the reduced-entry regime alone would give BUY ½, so it is never the blocking reason of a WAIT
            res["reasons"] = note + ([r for r in reasons if not r.startswith("Market regime allows only reduced")] or reasons)
        result[s["id"]] = res | ({"watch_only": True} if res["action"] in ("wait", "skip") and watch_only(key) else {})
    return [{**s, "action_now": result[s["id"]]} for s in [*signals, *(after or [])]]
