"""Go-live checklist (design: docs/superpowers/specs/2026-12-23-real-world-trading-design.md, G8).

"Ready for small real money" only when every required item holds, from your own paper-trading data. The app never
moves real money itself.
"""
from __future__ import annotations

import json
from datetime import date

from app import db
from app.config import get_param

CLOSED = ("target", "stop", "expired", "trail")
MIN_DAYS, MIN_FILLS, MIN_TRADES = 90, 30, 30


def readiness(conn, store, today: date) -> dict:
    from app.alpaca import slippage_summary
    from app.engine.costs import cost_of
    from app.engine.health import signal_health

    items = []

    def add(id_, label, ok, detail, required=True):
        items.append({"id": id_, "label": label, "ok": bool(ok), "detail": detail, "required": required})

    keys = bool(get_param("alpaca.key_id")) and bool(get_param("alpaca.secret"))
    on = {k: bool(get_param(f"alpaca.{k}")) for k in ("enabled", "auto", "portfolios")}
    missing = [n for k, n in (("enabled", "Alpaca on"), ("auto", "send automatically"), ("portfolios", "trade the portfolios too")) if not on[k]]
    add("paper_on", "Paper trading on for signals and portfolios", keys and not missing,
        "all on" if keys and not missing else ", ".join((["paper keys"] if not keys else []) + missing) + " — in Admin → Connections")

    fills = [f for f in (json.loads(r[0]).get("fill") for r in conn.execute("SELECT json FROM alpaca_orders")) if f]
    if fills:
        first = min(date.fromisoformat(str(f["filled_at"])[:10]) for f in fills)
        days = (today - first).days
        add("time", f"At least {MIN_DAYS} days on paper", days >= MIN_DAYS, f"{days} days since the first fill ({first})")
    else:
        add("time", f"At least {MIN_DAYS} days on paper", False, "no paper fill yet")
    add("fills", f"At least {MIN_FILLS} paper fills", len(fills) >= MIN_FILLS, f"{len(fills)} of {MIN_FILLS}")

    s = slippage_summary(conn)
    if s["n"] >= MIN_FILLS and s["avg_pct"] is not None:
        rt = 2 * max(0.0, s["avg_pct"]) / 100
        add("slippage", "Real slippage within your cost setting", rt <= cost_of("stocks"),
            f"round trip {rt * 100:.2f}% vs {cost_of('stocks') * 100:.2f}% in the settings")
    else:
        add("slippage", "Real slippage within your cost setting", False, f"measured after {MIN_FILLS} fills ({s['n']} so far)")

    rs = [float(r["r"]) for r in db.closed_outcomes(conn) if not r["vetoed"] and r["state"] in CLOSED and r["r"] is not None]
    avg = sum(rs) / len(rs) if rs else None
    if len(rs) >= MIN_TRADES:
        add("live", "Live signal results above zero", avg > 0, f"{len(rs)} closed live trades, {avg:+.2f}R a trade")
    else:
        add("live", "Live signal results above zero", False, f"{len(rs)} of {MIN_TRADES} closed live trades")

    from app.engine.health import portfolio_warnings
    tested = {"stocks": 0.001, "crypto": 0.002}   # the costs of the whole-account test
    over = [f"{m} {cost_of(m) * 100:.2f}% (tested {t * 100:.1f}%)" for m, t in tested.items() if cost_of(m) > t + 1e-12]
    add("costs", "Your costs within what the backtest passed with", not over,
        "; ".join(over) + " — every step up in costs shrinks the lead over SPY; at three times these it is gone" if over
        else "stocks ≤ 0.1%, crypto ≤ 0.2% a round trip")

    paused = [f"{sid} ({m})" for (sid, m), h in signal_health(conn).items() if h["status"] == "paused" and h["pause_on"]]
    paused += [f"{k} (warning)" for k in portfolio_warnings(conn, store)]
    add("health", "No strategy paused or warned by the health check", not paused, ", ".join(paused) if paused else "none")

    j = db.verify_journal(conn)
    add("journal", "Signal journal intact", j["ok"], f"{j['n']} entries" if j["ok"] else f"broken at entry #{j['broken_at']}")

    problems = []
    for m in ("stocks", "crypto"):
        last = next((r for r in db.recent_runs(conn, 50) if r["market"] == m), None)
        summ = (last or {}).get("summary") or {}
        if summ.get("stale_data") or summ.get("source_mismatch"):
            problems.append(m)
    add("data", "Latest data fresh and confirmed by a second source", not problems,
        "stale or disputed prices in the last " + " and ".join(problems) + " run" if problems else "no problem in the last runs")

    t_s, t_c = float(get_param("account.tax_pct_stocks") or 0), float(get_param("account.tax_pct_crypto") or 0)
    add("tax", "Your tax rates set", t_s > 0 or t_c > 0, f"stocks {t_s:g}%, crypto {t_c:g}%", required=False)

    req = [i for i in items if i["required"]]
    passed = sum(i["ok"] for i in req)
    return {"ready": passed == len(req), "passed": passed, "required": len(req), "items": items}
