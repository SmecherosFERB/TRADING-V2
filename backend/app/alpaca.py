"""Alpaca paper trading: today's stock BUYs, sized by the app's own portfolio limits, go to the user's free Alpaca
**paper** account as bracket orders (entry + the plan's stop + 2R target). Real fills and slippage, no real money.

- Paper only: the address is fixed to paper-api.alpaca.markets; this module cannot reach a live account.
- Each signal is sent once (client_order_id "tv2-<signal id>"; Alpaca also refuses a repeat).
- Longs on stocks only, whole shares (Alpaca bracket orders need whole shares). Shorts and crypto are not sent.
- Orders are "good till cancelled", so that the stop and the target stay after the day of the purchase. An entry is meant
  for one session only, like the signal: what didn't fill in it is cancelled at the next run.
- The keys are the user's own (Admin → Connections); the secret is never sent back to the browser and
  is used only for requests to Alpaca.
"""
from __future__ import annotations

import json
import logging
import math
from datetime import UTC, date, datetime
from pathlib import Path

import requests
from fastapi import APIRouter, HTTPException

from app import db
from app.config import get_param
from app.engine.actions import apply_limits
from app.store import last_completed_session

log = logging.getLogger(__name__)

PAPER = "https://paper-api.alpaca.markets/v2"
BUY_ACTIONS = ("buy", "buy_half")
SENT = ("sent", "already sent")


class AlpacaError(Exception):
    def __init__(self, status: int, message: str):
        super().__init__(f"Alpaca {status}: {message}")
        self.status, self.message = status, message


def _session():
    s = requests.Session()
    s.headers["User-Agent"] = "TRADING-V2"
    return s


class Alpaca:
    def __init__(self, key: str, secret: str, session=None):
        self._headers = {"APCA-API-KEY-ID": key, "APCA-API-SECRET-KEY": secret}
        self._s = session or _session()

    def _req(self, method: str, path: str, body: dict | None = None, params: dict | None = None):
        r = self._s.request(method, f"{PAPER}/{path}", json=body, headers=self._headers, timeout=20, params=params)
        try:
            data = r.json()
        except ValueError:
            data = {}
        if not 200 <= r.status_code < 300:
            msg = data.get("message") if isinstance(data, dict) else None
            raise AlpacaError(r.status_code, msg or "request failed")
        return data

    def account(self) -> dict:
        return self._req("GET", "account")

    def positions(self) -> list[dict]:
        return self._req("GET", "positions")

    def orders(self, limit: int = 50) -> list[dict]:
        return self._req("GET", "orders", params={"status": "all", "limit": limit, "direction": "desc"})

    def orders_nested(self, limit: int = 500) -> list[dict]:
        """All recent orders with their bracket legs (stop loss, take profit)."""
        return self._req("GET", "orders", params={"status": "all", "limit": limit, "direction": "desc", "nested": "true"})

    def order(self, order_id: str) -> dict:
        """One order with its bracket legs, however old."""
        return self._req("GET", f"orders/{order_id}", params={"nested": "true"})

    def cancel(self, order_id: str) -> None:
        self._req("DELETE", f"orders/{order_id}")

    def submit(self, order: dict) -> dict:
        return self._req("POST", "orders", body=order)

    def order_by_client_id(self, client_order_id: str) -> dict:
        return self._req("GET", "orders:by_client_order_id", params={"client_order_id": client_order_id})


def _px(x: float) -> str:
    """Alpaca accepts 2 decimals at $1 and above, 4 below."""
    return f"{x:.2f}" if x >= 1 else f"{x:.4f}"


def order_for(s: dict) -> dict:
    """A BUY signal as an Alpaca bracket order: buy (market at the open, or buy stop at the entry), with the plan's
    stop loss and 2R take profit attached."""
    o = {"symbol": s["symbol"], "qty": str(int(math.floor(float(s["action_now"]["qty"])))), "side": "buy",
         "type": "stop" if s.get("entry_type") == "buy_stop" else "market"}
    if o["type"] == "stop":
        o["stop_price"] = _px(float(s["entry"]))
    if get_param("alpaca.price_cap"):   # optional cap (2026-12-23, G10: tested, not adopted): no fill past entry + n R
        cap = float(s["entry"]) + float(get_param("alpaca.price_cap_r")) * abs(float(s["entry"]) - float(s["stop"]))
        o["type"] = "stop_limit" if o["type"] == "stop" else "limit"
        o["limit_price"] = _px(cap)
    o.update({"time_in_force": "gtc", "order_class": "bracket", "client_order_id": f"tv2-{s['id']}",
              "take_profit": {"limit_price": _px(float(s["target_2r"]))},
              "stop_loss": {"stop_price": _px(float(s["stop"]))}})
    return o


def _skip_reason(s: dict) -> str | None:
    a = s.get("action_now") or {}
    if s.get("market") != "stocks":
        return "Only stocks are sent to Alpaca"
    if a.get("action") not in BUY_ACTIONS:
        return f"Not a BUY ({a.get('action')})"
    if float(a.get("qty") or 0) < 1:
        return "Less than one whole share (Alpaca needs whole shares for orders with a stop and target)"
    return None


def send_buys(client: Alpaca, signals: list[dict], sent_log: dict) -> list[dict]:
    """Send each BUY once. `sent_log` (signal id → earlier result) is updated in place."""
    out = []
    for s in signals:
        base = {"signal_id": s["id"], "symbol": s["symbol"]}
        if (why := _skip_reason(s)) is not None:
            out.append(base | {"status": "skipped", "reason": why})
            continue
        if sent_log.get(s["id"], {}).get("status") in SENT:
            out.append(base | {"status": "already sent", "order_id": sent_log[s["id"]].get("order_id")})
            continue
        order = order_for(s)
        try:
            r = client.submit(order)
            res = base | {"status": "sent", "order_id": r.get("id"), "qty": order["qty"], "order": order}
        except AlpacaError as e:
            if e.status == 422 and "client_order_id" in e.message:         # the reply to an earlier try was lost
                res = base | {"status": "already sent", "reason": "Alpaca already has this order"}
                try:
                    res["order_id"] = client.order_by_client_id(order["client_order_id"]).get("id")
                except (AlpacaError, requests.RequestException):
                    pass
            else:
                res = base | {"status": "error", "reason": e.message, "order": order}
        except requests.RequestException as e:
            res = base | {"status": "error", "reason": f"Alpaca not reachable: {e.__class__.__name__}"}
        sent_log[s["id"]] = res
        out.append(res)
    return out


# ---- the app side ---------------------------------------------------------------------------------------------
def settings_ok() -> tuple[bool, bool, str, str]:
    key, secret = str(get_param("alpaca.key_id") or ""), str(get_param("alpaca.secret") or "")
    return bool(get_param("alpaca.enabled")), bool(key and secret), key, secret


def client_from_settings() -> Alpaca | None:
    enabled, configured, key, secret = settings_ok()
    return Alpaca(key, secret) if enabled and configured else None


def todays_buys(conn) -> list[dict]:
    """Today's stock BUYs after the portfolio limits — the same allocation the Today page shows."""
    latest = []
    for m in ("stocks", "crypto"):
        if (d := db.latest_signal_date(conn, m)) is not None:
            latest += db.list_signals(conn, market=m, signal_date=d)
    from app.engine.health import paused
    rows = apply_limits(latest, db.list_positions(conn, "open"), db.get_settings(conn), paused=paused(conn))
    return [r for r in rows if r["market"] == "stocks" and r["action_now"]["action"] in BUY_ACTIONS]


def load_log(conn) -> dict:
    return {r["signal_id"]: json.loads(r["json"]) for r in conn.execute("SELECT signal_id, json FROM alpaca_orders")}


def save_results(conn, results: list[dict]) -> None:
    now = datetime.now(UTC).isoformat()
    for r in results:
        if r["status"] == "skipped" or (r["status"] == "already sent" and conn.execute(
                "SELECT 1 FROM alpaca_orders WHERE signal_id=? AND status IN ('sent', 'already sent')", (r["signal_id"],)).fetchone()):
            continue                                      # its row stays: it may hold the fill by now
        conn.execute("INSERT OR REPLACE INTO alpaca_orders(signal_id, symbol, status, json, updated_at) VALUES (?,?,?,?,?)",
                     (r["signal_id"], r["symbol"], r["status"], json.dumps(r), now))
    conn.commit()


def send_todays_buys(conn, client: Alpaca) -> list[dict]:
    sent_log = load_log(conn)
    results = send_buys(client, todays_buys(conn), sent_log)
    save_results(conn, results)
    return results


# ---- automatic paper fills and slippage (design 2026-12-12, U6) -----------------------------------------------
FILL_NOTE = "Alpaca paper fill (synced automatically)"


def _day(ts: str) -> date:
    return date.fromisoformat(str(ts)[:10])


def _record_fill(conn, sid: int, symbol: str, fill: dict) -> None:
    row = conn.execute("SELECT json FROM alpaca_orders WHERE signal_id=?", (sid,)).fetchone()
    data = json.loads(row[0]) if row else {"signal_id": sid, "symbol": symbol, "status": "sent"}
    data["fill"] = fill
    conn.execute("INSERT OR REPLACE INTO alpaca_orders(signal_id, symbol, status, json, updated_at) VALUES (?,?,?,?,?)",
                 (sid, symbol, data.get("status", "sent"), json.dumps(data), datetime.now(UTC).isoformat()))
    conn.commit()


ENDED = ("filled", "canceled", "expired", "rejected", "replaced", "done_for_day")


def _app_orders(conn, client: Alpaca) -> list[dict]:
    """The app's recent orders, and the older ones whose position is still open (Alpaca lists the last 500)."""
    out = [o for o in client.orders_nested() if str(o.get("client_order_id") or "").startswith("tv2-")]
    seen = {str(o["client_order_id"]) for o in out}
    log_ = load_log(conn)
    for p in db.list_positions(conn, "open"):
        oid = log_.get(p["signal_id"], {}).get("order_id")
        if oid and f"tv2-{p['signal_id']}" not in seen and (p.get("note") or "").startswith(FILL_NOTE):
            try:
                out.append(client.order(oid))
            except AlpacaError as e:
                log.warning("Alpaca: order of %s not read: %s", p["symbol"], e.message)
    return out


def _cancel_missed(client: Alpaca, o: dict, signal_date: str, session: date) -> None:
    """An entry that didn't fill (completely) in the session after its signal: too late now."""
    if o.get("status") in ENDED or not o.get("id") or session <= _day(signal_date):
        return
    try:
        client.cancel(o["id"])
        log.info("Alpaca: %s did not fill in its session, order cancelled", o.get("symbol"))
    except AlpacaError as e:
        log.warning("Alpaca: order of %s not cancelled: %s", o.get("symbol"), e.message)


def sync_fills(conn, client: Alpaca, now: datetime | None = None) -> dict:
    """Read back the app's orders (client_order_id "tv2-<signal id>"): a filled entry becomes a recorded position at
    its real fill price, quantity and date; a filled stop or target closes the position it opened. Positions you
    recorded yourself are never changed. Each entry's slippage vs the plan is kept. An entry its session left (partly)
    unfilled is cancelled; the part that was bought is recorded once the order has ended."""
    opened = closed = 0
    session = last_completed_session("stocks", now or datetime.now(UTC))
    for o in _app_orders(conn, client):
        try:
            sid = int(str(o["client_order_id"])[4:])
        except ValueError:
            continue
        sig = db.get_signal(conn, sid)
        if sig is None:
            continue
        _cancel_missed(client, o, sig["signal_date"], session)
        pos = next((p for p in db.list_positions(conn) if p["signal_id"] == sid), None)
        if pos is None and o.get("status") in ENDED and float(o.get("filled_qty") or 0) > 0:
            fill, qty = float(o["filled_avg_price"]), float(o["filled_qty"])
            pid = db.add_position(conn, sig, fill, qty, _day(o["filled_at"]), (sig.get("context") or {}).get("sector"), FILL_NOTE)
            pos = db.get_position(conn, pid)
            one_r = abs(float(sig["entry"]) - float(sig["stop"]))
            _record_fill(conn, sid, sig["symbol"], {
                "planned": float(sig["entry"]), "price": fill, "qty": qty, "filled_at": o["filled_at"],
                "slippage_pct": (fill / float(sig["entry"]) - 1) * 100, "slippage_r": (fill - float(sig["entry"])) / one_r if one_r else None,
                "entry_type": sig.get("entry_type")})
            opened += 1
            log.info("Alpaca fill recorded: %s %s @ %s", sig["symbol"], qty, fill)
        if pos is not None and pos["status"] == "open" and (pos.get("note") or "").startswith(FILL_NOTE):
            leg = next((leg for leg in o.get("legs") or [] if leg.get("status") == "filled"), None)
            if leg is not None:
                db.close_position(conn, pos["id"], float(leg["filled_avg_price"]), _day(leg["filled_at"]))
                closed += 1
                log.info("Alpaca exit recorded: %s @ %s", sig["symbol"], leg["filled_avg_price"])
    return {"opened": opened, "closed": closed}


def slippage_summary(conn) -> dict:
    """Average entry slippage of the synced fills; after 30+ a suggested round-trip stock cost (slippage both ways)."""
    fills = [f for f in (json.loads(r[0]).get("fill") for r in conn.execute("SELECT json FROM alpaca_orders")) if f]
    n = len(fills)
    if not n:
        return {"n": 0, "avg_pct": None, "avg_r": None, "suggested_cost": None}
    pct = sum(f["slippage_pct"] for f in fills) / n
    rs = [f["slippage_r"] for f in fills if f.get("slippage_r") is not None]
    return {"n": n, "avg_pct": round(pct, 4), "avg_r": round(sum(rs) / len(rs), 4) if rs else None,
            "suggested_cost": round(max(0.0, 2 * pct / 100), 5) if n >= 30 else None}


def after_stocks_run(conn) -> None:
    """Called when a stocks run finishes: records fills of earlier orders, then sends today's BUYs when Alpaca is on
    with "send automatically"."""
    client = client_from_settings()
    if client is None:
        return
    try:
        res = sync_fills(conn, client)
        log.info("Alpaca fills: %s opened, %s closed", res["opened"], res["closed"])
    except (AlpacaError, requests.RequestException) as e:
        log.warning("Alpaca fills not read: %s", e)
    if not get_param("alpaca.auto"):
        return
    results = send_todays_buys(conn, client)
    sent = [r["symbol"] for r in results if r["status"] == "sent"]
    errors = [f"{r['symbol']}: {r['reason']}" for r in results if r["status"] == "error"]
    log.info("Alpaca: sent %s; errors %s", sent or "none", errors or "none")


def portfolio_ledger_from(db_path: Path) -> dict:
    from app.alpaca_portfolios import costs, fills, last_sent, ledger
    conn = db.connect(db_path)
    try:
        return {"holdings": [{"key": k, "symbol": s, "qty": q} for (k, s), q in sorted(ledger(conn).items())],
                "last_sent": last_sent(conn), "fills": fills(conn)[:30], "costs": costs(conn)}
    finally:
        conn.close()


def slippage_summary_from(db_path: Path) -> dict:
    conn = db.connect(db_path)
    try:
        return slippage_summary(conn)
    finally:
        conn.close()


def after_run_portfolios(conn, store) -> list[dict]:
    """After any run: send new portfolio rebalances when "Trade the portfolios too" is on (2026-12-23, G7)."""
    if not get_param("alpaca.portfolios"):
        return []
    client = client_from_settings()
    if client is None:
        return []
    from app.alpaca_portfolios import ready_targets, send_rebalances, sync_orders
    try:
        sync_orders(conn, client, store)
    except requests.RequestException as e:
        log.warning("Alpaca portfolio fills not read: %s", e.__class__.__name__)
    res = send_rebalances(conn, client, ready_targets(conn, store))
    if res:
        log.info("Alpaca portfolios: %s", ", ".join(f"{r['side']} {r['qty']} {r['symbol']} ({r['status']})" for r in res))
    return res


def make_alpaca_router(db_path: Path, store=None) -> APIRouter:
    r = APIRouter(prefix="/api/alpaca", tags=["alpaca"])

    @r.get("/status")
    def status():
        enabled, configured, *_ = settings_ok()
        conn = db.connect(db_path)
        try:
            sent = [json.loads(x["json"]) | {"updated_at": x["updated_at"]} for x in conn.execute(
                "SELECT json, updated_at FROM alpaca_orders ORDER BY updated_at DESC LIMIT 50")]
        finally:
            conn.close()
        out = {"enabled": enabled, "configured": configured, "auto": bool(get_param("alpaca.auto")), "paper": True,
               "account": None, "positions": [], "orders": [], "sent": sent, "error": None,
               "slippage": slippage_summary_from(db_path), "portfolios": portfolio_ledger_from(db_path),
               "trade_portfolios": bool(get_param("alpaca.portfolios"))}
        client = client_from_settings()
        if client is None:
            return out
        try:
            a = client.account()
            out["account"] = {k: float(a[k]) for k in ("equity", "cash", "buying_power") if k in a} | {"status": a.get("status")}
            out["positions"] = [{"symbol": p["symbol"], "qty": float(p["qty"]), "avg_entry_price": float(p["avg_entry_price"]),
                                 "market_value": float(p["market_value"]), "unrealized_pl": float(p["unrealized_pl"])}
                                for p in client.positions()]
            out["orders"] = [{k: o.get(k) for k in ("id", "client_order_id", "symbol", "qty", "side", "type", "status",
                                                     "stop_price", "filled_avg_price", "submitted_at")} for o in client.orders()]
        except AlpacaError as e:
            out["error"] = "Alpaca refused the keys — check them in Admin → Connections" if e.status in (401, 403) else e.message
        except requests.RequestException:
            out["error"] = "Alpaca is not reachable right now"
        return out

    @r.post("/sync")
    def sync():
        client = client_from_settings()
        if client is None:
            raise HTTPException(400, "Turn on Alpaca and add your paper keys in Admin → Connections first")
        conn = db.connect(db_path)
        try:
            from app.alpaca_portfolios import sync_orders
            return sync_fills(conn, client) | {"slippage": slippage_summary(conn), "portfolio_orders": sync_orders(conn, client, store)}
        except AlpacaError as e:
            raise HTTPException(502, e.message) from e
        finally:
            conn.close()

    @r.post("/portfolios/send")
    def send_portfolios():
        client = client_from_settings()
        if client is None:
            raise HTTPException(400, "Turn on Alpaca and add your paper keys in Admin → Connections first")
        from app.alpaca_portfolios import ready_targets, send_rebalances
        conn = db.connect(db_path)
        try:
            return {"results": send_rebalances(conn, client, ready_targets(conn, store))}
        finally:
            conn.close()

    @r.post("/send")
    def send():
        client = client_from_settings()
        if client is None:
            raise HTTPException(400, "Turn on Alpaca and add your paper keys in Admin → Connections first")
        conn = db.connect(db_path)
        try:
            return {"results": send_todays_buys(conn, client)}
        finally:
            conn.close()

    return r
