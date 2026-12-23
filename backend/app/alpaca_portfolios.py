"""The portfolio strategies on Alpaca **paper** (2026-12-23, G7): real fills for the money the portfolios hold.

- Targets come from the same functions as the portfolio cards (what each portfolio holds since its last rebalance,
  in money, from your capital setting).
- Each portfolio trades only its own ledger (what the app bought for it), so it never sells your signal positions
  and two portfolios holding the same symbol stay separate.
- Orders go out once per new rebalance: between rebalances, price moves don't trigger trades. A failed order is
  retried at the next run; orders under $10 are skipped, and so is a change inside the no-trade band
  (`account.rebalance_band_pct`; the Core book has its own band).
- ETFs: fractional market orders, valid for the next session. Coins: Alpaca crypto ("BTC/USD"), good till cancelled;
  a coin Alpaca doesn't list is reported as an error and skipped.
"""
from __future__ import annotations

import logging
import math
from datetime import UTC, datetime

from app import db
from app.config import get_param

log = logging.getLogger(__name__)

MIN_ORDER_USD = 10.0
SHORT = {"momentum_portfolio:stocks": "mps", "momentum_portfolio:crypto": "mpc", "core_book": "cb", "crypto_trend": "ct"}

DDL = """CREATE TABLE IF NOT EXISTS alpaca_portfolio(key TEXT NOT NULL, symbol TEXT NOT NULL, market TEXT NOT NULL,
  qty REAL NOT NULL, updated_at TEXT NOT NULL, PRIMARY KEY(key, symbol))"""


def _fmt_qty(q: float, market: str) -> str:
    return f"{q:.6f}".rstrip("0").rstrip(".") if market == "crypto" else f"{q:.4f}".rstrip("0").rstrip(".")


def plan_orders(targets: list[dict], ledger: dict[tuple[str, str], float], last_sent: dict[str, str]
                ) -> tuple[list[dict], dict[str, str]]:
    """Orders that bring each newly rebalanced portfolio from its ledger to its targets, and the rebalance date
    each such portfolio will be marked as sent at."""
    keys: dict[str, str] = {}
    for x in targets:
        keys[x["key"]] = x["rebalanced_on"]
    new = {k: on for k, on in keys.items() if last_sent.get(k) != on}
    orders = []
    for key, on in new.items():
        want = {x["symbol"]: x for x in targets if x["key"] == key}
        held = {sym: q for (k, sym), q in ledger.items() if k == key}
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
            orders.append({"key": key, "symbol": sym, "market": market, "delta": qty if delta > 0 else -qty, "order": o})
    return orders, new


def ledger(conn) -> dict[tuple[str, str], float]:
    conn.execute(DDL)
    return {(r[0], r[1]): float(r[2]) for r in conn.execute("SELECT key, symbol, qty FROM alpaca_portfolio")}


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
        results.append(base | {"status": status, "qty": f"{qty:g}" if status != "sent" else base["qty"]})
    for key, on in new.items():
        if key not in failed:
            db.set_meta(conn, f"alpaca_pf_sent.{key}", on)
    conn.execute("DELETE FROM alpaca_portfolio WHERE abs(qty) < 1e-9")
    conn.commit()
    return results


def current_targets(conn, store) -> list[dict]:
    """What each enabled portfolio holds now, in money (the same numbers as the portfolio cards)."""
    from app.engine.corebook.live import core_now
    from app.engine.portfolio_track import (
        PER_YEAR,
        band,
        core_inputs,
        crypto_trend_inputs,
        momentum_inputs,
    )
    from app.engine.portfolios import crypto_trend_now, momentum_now

    capital = float(db.get_settings(conn)["capital"])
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
        r = core_now(core_inputs(store), cb["capital_pct"], capital)
        if r["available"]:
            out += [{"key": "core_book", "symbol": a["symbol"], "market": a["market"], "amount": a["amount"], "close": a["close"],
                     "rebalanced_on": r["rebalanced_on"], "band_usd": r["band"] * r["budget"]} for a in r["assets"]]
    ct = get_param("strategies.crypto_trend")
    if ct["enabled"]:
        r = crypto_trend_now(crypto_trend_inputs(store), ct, capital)
        if r.get("available"):
            out += [{"key": "crypto_trend", "symbol": a["symbol"], "market": "crypto", "amount": a["amount"],
                     "close": a["close"], "rebalanced_on": r["rebalanced_on"], "band_usd": band() * a["amount"]} for a in r["assets"]]
    return out
