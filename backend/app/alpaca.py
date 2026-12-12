"""Alpaca paper trading: today's stock BUYs, sized by the app's own portfolio limits, go to the user's free Alpaca
**paper** account as bracket orders (entry + the plan's stop + 2R target). Real fills and slippage, no real money.

- Paper only: the address is fixed to paper-api.alpaca.markets; this module cannot reach a live account.
- Each signal is sent once (client_order_id "tv2-<signal id>"; Alpaca also refuses a repeat).
- Longs on stocks only, whole shares (Alpaca bracket orders need whole shares). Shorts and crypto are not sent.
- Orders are "day" orders: sent after the US close, they are live for the next session only, like the signal.
- The keys are the user's own (Admin → Connections); the secret is never sent back to the browser and
  is used only for requests to Alpaca.
"""
from __future__ import annotations

import json
import logging
import math
from datetime import UTC, datetime
from pathlib import Path

import requests
from fastapi import APIRouter, HTTPException

from app import db
from app.config import get_param
from app.engine.actions import apply_limits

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

    def submit(self, order: dict) -> dict:
        return self._req("POST", "orders", body=order)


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
    o.update({"time_in_force": "day", "order_class": "bracket", "client_order_id": f"tv2-{s['id']}",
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
        return "Less than one whole share"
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
            if e.status == 422 and "client_order_id" in e.message:
                res = base | {"status": "already sent", "reason": "Alpaca already has this order"}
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
        if r["status"] == "skipped":
            continue
        conn.execute("INSERT OR REPLACE INTO alpaca_orders(signal_id, symbol, status, json, updated_at) VALUES (?,?,?,?,?)",
                     (r["signal_id"], r["symbol"], r["status"], json.dumps(r), now))
    conn.commit()


def send_todays_buys(conn, client: Alpaca) -> list[dict]:
    sent_log = load_log(conn)
    results = send_buys(client, todays_buys(conn), sent_log)
    save_results(conn, results)
    return results


def after_stocks_run(conn) -> None:
    """Called when a stocks run finishes: sends today's BUYs when Alpaca is on with "send automatically"."""
    if not get_param("alpaca.auto"):
        return
    client = client_from_settings()
    if client is None:
        return
    results = send_todays_buys(conn, client)
    sent = [r["symbol"] for r in results if r["status"] == "sent"]
    errors = [f"{r['symbol']}: {r['reason']}" for r in results if r["status"] == "error"]
    log.info("Alpaca: sent %s; errors %s", sent or "none", errors or "none")


def make_alpaca_router(db_path: Path) -> APIRouter:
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
               "account": None, "positions": [], "orders": [], "sent": sent, "error": None}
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
