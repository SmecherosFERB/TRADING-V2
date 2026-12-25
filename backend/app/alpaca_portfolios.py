"""The portfolio strategies on Alpaca **paper** (2026-12-23, G7): real fills for the money the portfolios hold.

- Targets come from the same functions as the portfolio cards (what each portfolio holds since its last rebalance,
  in money, from your capital setting).
- Each portfolio trades only its own ledger (what the app bought for it), so it never sells your signal positions
  and two portfolios holding the same symbol stay separate.
- Orders go out once per new rebalance: between rebalances, price moves don't trigger trades. A failed order is
  retried at the next run; orders under $10 are skipped, and so is a change inside the no-trade band
  (`account.rebalance_band_pct`; the Core book has its own band).
- ETFs: fractional market orders, valid for the next session. Coins: Alpaca crypto ("BTC/USD"), good till cancelled;
  a coin Alpaca doesn't list is reported as an error and skipped. Sells go before buys, so they free the cash.
- After every run the orders are read back: what an order really filled corrects the ledger, and its price next to the
  market's (the day's open for ETFs, the close the order was sized with for coins) is the real cost of trading.
"""
from __future__ import annotations

import logging
import math
from datetime import UTC, datetime

from app import db
from app.config import get_param
from app.engine.funds import EUROPEAN
from app.store import NY, is_split

log = logging.getLogger(__name__)

MIN_ORDER_USD = 10.0
BILLS = {"BIL", EUROPEAN["BIL"].symbol}
TOP_UP = 0.025        # of the simple mix: less than this waits for the next deposit
SHORT = {"momentum_portfolio:stocks": "mps", "momentum_portfolio:crypto": "mpc", "core_book": "cb", "crypto_trend": "ct"}

DDL = """CREATE TABLE IF NOT EXISTS alpaca_portfolio(key TEXT NOT NULL, symbol TEXT NOT NULL, market TEXT NOT NULL,
  qty REAL NOT NULL, updated_at TEXT NOT NULL, PRIMARY KEY(key, symbol))"""
DDL_ORDERS = """CREATE TABLE IF NOT EXISTS alpaca_portfolio_orders(client_order_id TEXT PRIMARY KEY, key TEXT NOT NULL,
  symbol TEXT NOT NULL, market TEXT NOT NULL, side TEXT NOT NULL, qty REAL NOT NULL, planned REAL, sent_at TEXT NOT NULL,
  status TEXT NOT NULL DEFAULT 'sent', filled_qty REAL, price REAL, filled_at TEXT, reference REAL)"""


def _fmt_qty(q: float, market: str) -> str:
    return f"{q:.6f}".rstrip("0").rstrip(".") if market == "crypto" else f"{q:.4f}".rstrip("0").rstrip(".")


def whole_value(amount: float, price: float) -> float:
    """What the whole shares that fit in `amount` cost. 24 shares' money divided by the price can come out as 23.9999999."""
    return math.floor(amount / price + 1e-6) * price if price else 0.0


def ready_targets(conn, store) -> list[dict]:
    """The targets of the portfolios whose prices are all there (see `waiting`)."""
    from app.engine.portfolio_track import waiting

    late = waiting(store)
    return [t for t in current_targets(conn, store) if t["key"] not in late]


def _top_up(want: dict[str, dict], held: dict[str, float], budget: float, whole: bool) -> dict[str, dict]:
    """The simple mix holds no T-bills: money not at work yet (a deposit) goes to the fund furthest below its share, once it is 2.5% of
    the book. Its wide band alone would leave a monthly deposit idle for a year. T-bills only take what whole shares leave over."""
    now = {s: held.get(s, 0.0) * x["close"] for s, x in want.items()}
    funds = [s for s in want if s not in BILLS]
    after = {s: now[s] if want[s]["amount"] > 0 and now[s] > 0 and abs(want[s]["amount"] - now[s]) <= want[s].get("band_usd", 0.0) else want[s]["amount"]
             for s in funds}
    rest = budget - sum(after.values())
    small, bought = TOP_UP * budget, [s for s in funds if after[s] - now[s] >= MIN_ORDER_USD]
    if rest >= small or (rest > 0 and bought):
        for s in sorted(bought if rest < small else funds, key=lambda s: after[s] - want[s]["amount"]):
            gap = max(0.0, want[s]["amount"] - after[s])
            more = rest if rest - gap < small else gap             # a few dollars over its share rather than a second order
            more = whole_value(more, want[s]["close"]) if whole else more
            after[s], rest = after[s] + more, rest - more
            if rest < small:
                break
    elif rest < 0:
        after = {s: a * budget / sum(after.values()) for s, a in after.items()} if any(after[s] > now[s] + MIN_ORDER_USD for s in funds) else after
        after = {s: whole_value(a, want[s]["close"]) if whole and abs(a - now[s]) > 0.01 else a for s, a in after.items()}
    moved = any(abs(after[s] - now[s]) >= MIN_ORDER_USD for s in funds)
    for s in want.keys() & BILLS:
        after[s] = whole_value(max(0.0, budget - sum(after[f] for f in funds)), want[s]["close"]) if whole and moved else now[s] if not moved else 0.0
    return {s: x | {"amount": after[s], "band_usd": 0.0} for s, x in want.items()}


def _settle(want: dict[str, dict], held: dict[str, float], whole: bool) -> dict[str, dict]:
    """The Core book's targets with small changes taken out and T-bills as what the other funds really leave, as in its simulation
    (`corebook.simulate.next_weights`): without this a wide band could ask for a buy and not for the T-bills that pay for it."""
    if any(x.get("simple") for x in want.values()):
        return _top_up(want, held, sum(x["amount"] for x in want.values()), whole)
    bills = next((s for s in (*want, *held) if s in BILLS), None)
    if bills not in want:
        return want
    now = {s: held.get(s, 0.0) * x["close"] for s, x in want.items()}
    after = {s: now[s] if x["amount"] > 0 and now[s] > 0 and abs(x["amount"] - now[s]) <= x.get("band_usd", 0.0) else x["amount"]
             for s, x in want.items() if s != bills}
    alone = all(s in want for s in held) and all(abs(a - now[s]) < MIN_ORDER_USD for s, a in after.items())
    budget, total = sum(x["amount"] for x in want.values()), sum(after.values())
    if total > budget > 0:
        after = {s: a * budget / total for s, a in after.items()}
        if whole:
            after = {s: a if want[s]["market"] == "crypto" else whole_value(a, want[s]["close"]) for s, a in after.items()}
    rest = max(0.0, budget - sum(after.values()))
    after[bills] = whole_value(rest, want[bills]["close"]) if whole else rest
    # when nothing else trades, T-bills keep their own band, so a few dollars of drift don't ask for an order
    return {s: x | {"amount": after[s], "band_usd": x.get("band_usd", 0.0) if alone else 0.0} for s, x in want.items()}


def plan_orders(targets: list[dict], ledger: dict[tuple[str, str], float], last_sent: dict[str, str], whole: bool = False
                ) -> tuple[list[dict], dict[str, str]]:
    """Orders that bring each newly rebalanced portfolio from its ledger to its targets, and the rebalance date
    each such portfolio will be marked as sent at. `whole`: T-bills are asked for in whole shares."""
    keys: dict[str, str] = {}
    for x in targets:
        keys[x["key"]] = x["rebalanced_on"]
    new = {k: on for k, on in keys.items() if last_sent.get(k) != on}
    orders = []
    for key, on in new.items():
        want = {x["symbol"]: x for x in targets if x["key"] == key}
        held = {sym: q for (k, sym), q in ledger.items() if k == key}
        want = _settle(want, held, whole)
        for sym in sorted(set(want) | set(held)):
            x = want.get(sym)
            market = x["market"] if x else ("crypto" if sym in ("BTC", "ETH") or key.endswith("crypto") or key == "crypto_trend" else "stocks")
            price = x["close"] if x else None
            target_qty = x["amount"] / x["close"] if x and x["close"] else 0.0
            delta = target_qty - held.get(sym, 0.0)
            if x is None:
                delta = -held.get(sym, 0.0)            # dropped out: sell all the portfolio holds
            qty = float(_fmt_qty(abs(delta), market) or 0)
            if qty <= 0 or (price is not None and qty * price < MIN_ORDER_USD):
                continue
            if x and x["amount"] > 0 and held.get(sym, 0.0) > 0 and qty * price <= x.get("band_usd", 0.0):
                continue
            o = {"symbol": f"{sym}/USD" if market == "crypto" else sym, "qty": _fmt_qty(qty, market),
                 "side": "buy" if delta > 0 else "sell", "type": "market",
                 "time_in_force": "gtc" if market == "crypto" else "day",
                 "client_order_id": f"tv2pf-{SHORT.get(key, key)}-{sym}-{on}"}
            orders.append({"key": key, "symbol": sym, "market": market, "delta": qty if delta > 0 else -qty,
                           "planned": price, "order": o})
    return sorted(orders, key=lambda o: o["delta"] > 0), new


def ledger(conn) -> dict[tuple[str, str], float]:
    conn.execute(DDL)
    return {(r[0], r[1]): float(r[2]) for r in conn.execute("SELECT key, symbol, qty FROM alpaca_portfolio")}


def rescale(conn, market: str, symbol: str, factor: float) -> None:
    """A split changes how many shares the ledger holds."""
    if is_split(factor):
        conn.execute(DDL)
        conn.execute("UPDATE alpaca_portfolio SET qty=qty/? WHERE market=? AND symbol=?", (factor, market, symbol))
        conn.commit()


def last_sent(conn) -> dict[str, str]:
    return {k: v for k in SHORT if (v := db.get_meta(conn, f"alpaca_pf_sent.{k}"))}


DEAD = ("canceled", "expired", "rejected")   # such an order holds only what it filled before


def _submit(client, order: dict) -> tuple[str, float]:
    """(status, quantity) of an accepted order. A lost reply makes the retry a duplicate: then Alpaca's own copy counts."""
    from app.alpaca import AlpacaError

    try:
        client.submit(order)
        return "sent", float(order["qty"])
    except AlpacaError as e:
        if e.status != 422 or "client_order_id" not in e.message:
            raise
    got = client.order_by_client_id(order["client_order_id"])
    return "already sent", float(got.get("filled_qty") or 0) if got.get("status") in DEAD else float(got["qty"])


def _coins(client) -> dict[str, float]:
    """Coins that can be sold, by pair without the slash. Alpaca's fee comes out of the coins bought, so an account
    holds a little less than was ordered. Empty when Alpaca can't say: the order then goes out as planned."""
    try:
        return {str(p["symbol"]).replace("/", ""): float(p.get("qty_available") or p["qty"]) for p in client.positions()}
    except Exception:  # noqa: BLE001 - only a safety cap
        return {}


def send_rebalances(conn, client, targets: list[dict]) -> list[dict]:
    """Send the orders; update the ledger for each accepted one; mark a portfolio sent once all its orders went."""
    from app.alpaca import AlpacaError

    conn.execute(DDL_ORDERS)
    orders, new = plan_orders(targets, ledger(conn), last_sent(conn))
    results, failed = [], set()
    coins = _coins(client) if any(o["market"] == "crypto" and o["delta"] < 0 for o in orders) else {}
    now = datetime.now(UTC).isoformat()
    for o in orders:
        pair = o["order"]["symbol"].replace("/", "")
        short = 0.0                                    # coins the fee took: gone from the ledger too
        if o["market"] == "crypto" and o["delta"] < 0 and 0 < coins.get(pair, 0.0) < -o["delta"]:
            o["order"]["qty"] = _fmt_qty(math.floor(coins[pair] * 1e6) / 1e6, "crypto")
            short = -o["delta"] - float(o["order"]["qty"])
        base = {"key": o["key"], "symbol": o["symbol"], "side": o["order"]["side"], "qty": o["order"]["qty"]}
        try:
            status, qty = _submit(client, o["order"])
        except AlpacaError as e:
            failed.add(o["key"])
            results.append(base | {"status": "error", "reason": e.message})
            continue
        except Exception as e:  # noqa: BLE001 - network
            failed.add(o["key"])
            results.append(base | {"status": "error", "reason": f"Alpaca not reachable: {e.__class__.__name__}"})
            continue
        if o["market"] == "crypto" and o["delta"] < 0:
            coins[pair] = coins.get(pair, 0.0) - qty
        cur = ledger(conn).get((o["key"], o["symbol"]), 0.0) + (qty if o["delta"] > 0 else -qty - short)
        conn.execute("INSERT OR REPLACE INTO alpaca_portfolio(key, symbol, market, qty, updated_at) VALUES (?,?,?,?,?)",
                     (o["key"], o["symbol"], o["market"], round(cur, 8), now))
        conn.execute("INSERT OR IGNORE INTO alpaca_portfolio_orders(client_order_id, key, symbol, market, side, qty, planned, sent_at)"
                     " VALUES (?,?,?,?,?,?,?,?)", (o["order"]["client_order_id"], o["key"], o["symbol"], o["market"],
                                                 o["order"]["side"], qty, o["planned"], now))
        results.append(base | {"status": status, "qty": f"{qty:g}" if status != "sent" else base["qty"]})
    for key, on in new.items():
        if key not in failed:
            db.set_meta(conn, f"alpaca_pf_sent.{key}", on)
    conn.execute("DELETE FROM alpaca_portfolio WHERE abs(qty) < 1e-9")
    conn.commit()
    return results


def sync_orders(conn, client, store) -> int:
    """Read back the orders still in flight. An order that ended with less than it asked for corrects the ledger (the
    next rebalance then trades from what is really held). Returns how many orders ended."""
    from app.alpaca import AlpacaError

    conn.execute(DDL_ORDERS)
    ended = 0
    for o in [dict(r) for r in conn.execute("SELECT * FROM alpaca_portfolio_orders WHERE status='sent'")]:
        try:
            got = client.order_by_client_id(o["client_order_id"])
        except AlpacaError as e:
            log.warning("Alpaca: order %s not read: %s", o["client_order_id"], e.message)
            continue
        if got.get("status") != "filled" and got.get("status") not in DEAD:
            continue
        filled = float(got.get("filled_qty") or 0)
        if (missing := o["qty"] - filled) > 1e-9:
            conn.execute("UPDATE alpaca_portfolio SET qty = qty + ? WHERE key=? AND symbol=?",
                         (missing if o["side"] == "sell" else -missing, o["key"], o["symbol"]))
            if o["side"] == "sell":        # sold out in the ledger, but it was not sold
                conn.execute("INSERT OR IGNORE INTO alpaca_portfolio(key, symbol, market, qty, updated_at) VALUES (?,?,?,?,?)",
                             (o["key"], o["symbol"], o["market"], missing, datetime.now(UTC).isoformat()))
        conn.execute("UPDATE alpaca_portfolio_orders SET status=?, filled_qty=?, price=?, filled_at=? WHERE client_order_id=?",
                     (got["status"], filled, float(got["filled_avg_price"]) if got.get("filled_avg_price") else None,
                      got.get("filled_at"), o["client_order_id"]))
        ended += 1
    for o in [dict(r) for r in conn.execute("SELECT * FROM alpaca_portfolio_orders WHERE price IS NOT NULL AND reference IS NULL")]:
        if (ref := _reference(o, store)) is not None:
            conn.execute("UPDATE alpaca_portfolio_orders SET reference=? WHERE client_order_id=?", (ref, o["client_order_id"]))
    conn.execute("DELETE FROM alpaca_portfolio WHERE abs(qty) < 1e-9")
    conn.commit()
    return ended


def _reference(o: dict, store) -> float | None:
    """The market's price for a filled order: a day order sent after the close fills at the next open."""
    if o["market"] == "crypto":
        return o["planned"]
    bars = store.load("stocks", o["symbol"]) if store is not None else None
    day = datetime.fromisoformat(str(o["filled_at"]).replace("Z", "+00:00")).astimezone(NY).date().isoformat()
    if bars is None or day not in bars.index.strftime("%Y-%m-%d"):
        return None                                    # today's bar arrives with the next stocks run
    return float(bars.loc[day, "open"])


def fills(conn) -> list[dict]:
    """The filled portfolio orders, newest first; `cost_pct` is what the fill cost next to the market's price (either side)."""
    conn.execute(DDL_ORDERS)
    out = []
    for r in conn.execute("SELECT * FROM alpaca_portfolio_orders WHERE filled_qty > 0 ORDER BY filled_at DESC"):
        o = dict(r)
        sign = 1 if o["side"] == "buy" else -1
        o["cost_pct"] = round(sign * (o["price"] / o["reference"] - 1) * 100, 4) if o["price"] and o["reference"] else None
        out.append(o)
    return out


def costs(conn) -> dict[str, dict]:
    """Average cost of one trade per market, in % (a round trip is twice that; Alpaca's crypto fee comes on top)."""
    out = {}
    for m in ("stocks", "crypto"):
        c = [f["cost_pct"] for f in fills(conn) if f["market"] == m and f["cost_pct"] is not None]
        out[m] = {"n": len(c), "avg_pct": round(sum(c) / len(c), 4) if c else None}
    return out


def current_targets(conn, store, capital: float | None = None) -> list[dict]:
    """What each enabled portfolio holds now, in money, on `capital` (your capital setting when not given)."""
    from app.engine.corebook.live import core_now, kept_as
    from app.engine.portfolio_track import (
        PER_YEAR,
        band,
        core_inputs,
        crypto_trend_inputs,
        momentum_inputs,
    )
    from app.engine.portfolios import crypto_trend_now, momentum_now

    capital = float(db.get_settings(conn)["capital"]) if capital is None else capital
    out: list[dict] = []
    mp = get_param("strategies.momentum_portfolio")
    for m in ("stocks", "crypto"):
        if not (mp["enabled"] and mp["markets"].get(m, True)):
            continue
        universe, bench = momentum_inputs(store, m)
        if bench is None:
            continue
        r = momentum_now(universe, bench, {**mp[m], "per_year": PER_YEAR[m]}, capital)
        if r.get("available"):
            out += [{"key": f"momentum_portfolio:{m}", "symbol": h["symbol"], "market": m, "amount": h["amount"],
                     "close": h["close"], "rebalanced_on": r["rebalanced_on"], "band_usd": band() * h["amount"]} for h in r["holdings"]]
            if not r["holdings"]:   # in cash: a rebalance to nothing still sells what it held
                out.append({"key": f"momentum_portfolio:{m}", "symbol": "__CASH__", "market": m, "amount": 0.0,
                            "close": 1.0, "rebalanced_on": r["rebalanced_on"]})
    cb = get_param("strategies.core_book")
    if cb["enabled"]:
        r = core_now(core_inputs(store), cb["capital_pct"], capital, **kept_as(cb))
        if r["available"]:
            out += [{"key": "core_book", "symbol": a["symbol"], "market": a["market"], "amount": a["amount"], "close": a["close"],
                     "rebalanced_on": r["rebalanced_on"], "band_usd": r["band"] * r["budget"], "simple": r["simple"]} for a in r["assets"]
                    if not r["simple"] or a["amount"] > 0 or a["symbol"] == "BIL"]
    ct = get_param("strategies.crypto_trend")
    if ct["enabled"]:
        r = crypto_trend_now(crypto_trend_inputs(store), ct, capital)
        if r.get("available"):
            out += [{"key": "crypto_trend", "symbol": a["symbol"], "market": "crypto", "amount": a["amount"],
                     "close": a["close"], "rebalanced_on": r["rebalanced_on"], "band_usd": band() * a["amount"]} for a in r["assets"]]
    return out
