"""The portfolios in your own hands: which trades each rebalance asks for, and what you really hold.

The app works out the orders from the targets of every portfolio and what you confirmed you bought before. Confirming
records them at your prices; that makes the next list exact, and your account's value real. Nothing is sent anywhere.
"""
from __future__ import annotations

import math
from datetime import UTC, date, datetime

import pandas as pd

from app import db
from app.alpaca_portfolios import BILLS, MIN_ORDER_USD, current_targets, plan_orders, whole_value
from app.config import get_param
from app.engine.funds import EUROPEAN, believable, stands_for, to_buy
from app.engine.portfolio_track import WILD
from app.store import BarStore, is_split

NAMES = {"core_book": "Core book", "crypto_trend": "Fast crypto trend", "momentum_portfolio:stocks": "Momentum, stocks",
         "momentum_portfolio:crypto": "Momentum, crypto"}
DDL = """CREATE TABLE IF NOT EXISTS my_portfolio_trades(id INTEGER PRIMARY KEY, batch TEXT NOT NULL, key TEXT NOT NULL,
  symbol TEXT NOT NULL, market TEXT NOT NULL, qty REAL NOT NULL, price REAL NOT NULL, traded_on TEXT NOT NULL,
  rebalance TEXT NOT NULL, paid_price REAL, paid_qty REAL)"""


def _table(conn) -> None:
    """`price` and `qty` follow the price history (dividends, splits), so that returns are right; `paid_…` stay as you entered them."""
    conn.execute(DDL)
    if "paid_price" not in {r[1] for r in conn.execute("PRAGMA table_info(my_portfolio_trades)")}:
        conn.execute("ALTER TABLE my_portfolio_trades ADD COLUMN paid_price REAL")
        conn.execute("ALTER TABLE my_portfolio_trades ADD COLUMN paid_qty REAL")
        conn.execute("UPDATE my_portfolio_trades SET paid_price = price, paid_qty = qty")
        conn.commit()


def trades(conn) -> list[dict]:
    _table(conn)
    return [dict(r) for r in conn.execute("SELECT * FROM my_portfolio_trades ORDER BY traded_on, id")]


def holdings(rows: list[dict]) -> dict[tuple[str, str], float]:
    out: dict[tuple[str, str], float] = {}
    for t in rows:
        out[(t["key"], t["symbol"])] = out.get((t["key"], t["symbol"]), 0.0) + t["qty"]
    return {k: q for k, q in out.items() if abs(q) > 1e-9}


def realised(rows: list[dict], as_paid: bool = False) -> dict[int, float]:
    """Sale (its trade id) → profit against the average price of what was held then. `as_paid`: with the prices you entered, the same
    symbol of two portfolios counted together, as in your broker account; otherwise on the scale the returns use."""
    pools: dict[tuple, list[float]] = {}
    out = {}
    for t in rows:
        pool = pools.setdefault((t["market"], t["symbol"]) if as_paid else (t["key"], t["symbol"]), [0.0, 0.0])      # units, cost
        amount = abs(t["paid_price"] * t["paid_qty"] if as_paid else t["price"] * t["qty"])
        if t["qty"] > 0:
            pool[0], pool[1] = pool[0] + t["qty"], pool[1] + amount
            continue
        cost = pool[1] * min(1.0, -t["qty"] / pool[0]) if pool[0] > 1e-9 else amount
        out[t["id"]] = amount - cost
        pool[0], pool[1] = pool[0] + t["qty"], pool[1] - cost
    return out


def _done(rows: list[dict]) -> dict[str, str]:
    """Portfolio → the last rebalance you traded."""
    out: dict[str, str] = {}
    for t in rows:
        out[t["key"]] = max(out.get(t["key"], ""), t["rebalance"])
    return out


def _last_close(store: BarStore, market: str, symbol: str) -> float | None:
    b = store.load(market, symbol)
    return None if b is None or b.empty else float(b["close"].dropna().iloc[-1])


def _closes(rows: list[dict], store: BarStore) -> dict[tuple[str, str], pd.Series]:
    """Each traded symbol's closes. A trade newer than the last stored close is the newest price known, so it counts until that
    day's close arrives: otherwise a purchase shows a profit or a loss that never happened."""
    out: dict[tuple[str, str], pd.Series] = {}
    for k in {(t["market"], t["symbol"]) for t in rows}:
        b = store.load(*k)
        s = pd.Series(dtype=float) if b is None or b.empty else pd.Series(b["close"].to_numpy(dtype=float), index=b.index.date).dropna()
        end = s.index[-1] if len(s) else date.min
        newer = {d: t["price"] for t in rows if (t["market"], t["symbol"]) == k and (d := date.fromisoformat(t["traded_on"])) > end}
        out[k] = pd.concat([s, pd.Series(newer)]) if newer else s
    return out


def profit(conn, store: BarStore) -> float:
    """What the recorded portfolio trades have made so far, at the last known prices."""
    rows = trades(conn)
    last = {k: float(s.iloc[-1]) for k, s in _closes(rows, store).items()}
    return round(sum(t["qty"] * (last[(t["market"], t["symbol"])] - t["price"]) for t in rows), 6)


def capital_now(conn, store: BarStore) -> float:
    """What the portfolios are sized on: your capital setting plus what they have made, so profits are put to work and
    losses shrink the next trades (as in the backtests)."""
    return max(0.0, float(db.get_settings(conn)["capital"]) + profit(conn, store))


def _parts(targets: list[dict], key: str, capital: float) -> dict[str, float]:
    """Each symbol's part of the capital: changes only with a new check or with your settings."""
    return {t["symbol"]: round(t["amount"] / capital, 5) if capital else 0.0 for t in targets if t["key"] == key}


def _saved_check(conn, key: str, on: str, parts: dict[str, float], setting: float) -> dict | None:
    c = db.get_meta(conn, f"my_check.{key}") or {}
    same = (c.get("on") == on and c["capital"] == setting and c["parts"].keys() == parts.keys()
            and all(abs(c["parts"][s] - p) < 0.002 for s, p in parts.items()))
    return c if same else None


def _targets(conn, store: BarStore, capital: float) -> list[dict]:
    """What each portfolio holds now, in the funds you can buy."""
    return to_buy(current_targets(conn, store, capital), store)


def _whole(targets: list[dict]) -> list[dict]:
    """With "whole shares only": the nearest number of whole shares of each fund, and T-bills with what is left, so the list never
    costs more than the portfolio has. Coins stay in fractions."""
    if not get_param("account.whole_shares"):
        return targets
    out, bills = [], BILLS
    for key in dict.fromkeys(t["key"] for t in targets):
        mine = [t for t in targets if t["key"] == key]
        budget = sum(t["amount"] for t in mine)
        amount, extra = {}, {}                                    # symbol → dollars, and how far rounding took it above its target
        for t in mine:
            whole = t["market"] != "crypto" and t["close"] and t["symbol"] not in bills
            amount[t["symbol"]] = math.floor(t["amount"] / t["close"] + 0.5) * t["close"] if whole else t["amount"]
            extra[t["symbol"]] = amount[t["symbol"]] - t["amount"]
        price = {t["symbol"]: t["close"] for t in mine}
        spent = sum(a for s, a in amount.items() if s not in bills)
        for s in sorted((s for s in extra if extra[s] > 0), key=lambda s: -extra[s]):
            if spent <= budget + 0.01:
                break
            amount[s], spent = amount[s] - price[s], spent - price[s]
        for s in bills & amount.keys():
            amount[s] = whole_value(max(0.0, budget - spent), price[s])
        out += [t | {"amount": amount[t["symbol"]]} for t in sorted(mine, key=lambda t: t["symbol"] in bills)]
    return out


def decide(conn, store: BarStore) -> None:
    """After a run: write down which trades each new check asks for, at the closing prices it was made with. Without this a
    price move in the middle of the week could add a trade to the list, or take one away, although the check is weekly."""
    capital, setting = capital_now(conn, store), float(db.get_settings(conn)["capital"])
    targets, rows = _targets(conn, store, capital), trades(conn)
    planned, new = plan_orders(_whole(targets), holdings(rows), _done(rows), get_param("account.whole_shares"))
    for key, on in new.items():
        parts = _parts(targets, key, capital)
        if _saved_check(conn, key, on, parts, setting) is None:
            db.set_meta(conn, f"my_check.{key}", {"on": on, "parts": parts, "capital": setting,
                                                             "trade": [o["symbol"] for o in planned if o["key"] == key]})


def _decided(conn, targets: list[dict], capital: float) -> dict[str, set[str]]:
    """Portfolio → the symbols its newest check trades. Left out when the check or your settings have changed since."""
    out, setting = {}, float(db.get_settings(conn)["capital"])
    for key, on in {t["key"]: t["rebalanced_on"] for t in targets}.items():
        if (c := _saved_check(conn, key, on, _parts(targets, key, capital), setting)) is not None:
            out[key] = set(c["trade"])
    return out


def _possible(market: str, price: float, usual: float) -> bool:
    """A live price far from the last close is a mistake of the source: the list then keeps the close."""
    return believable(price, usual) if market == "europe" else abs(price / usual - 1) < WILD[market]


def _affordable(out: list[dict], cash: float, whole: bool) -> list[dict]:
    """The purchases never cost more than the cash there is and what the sales bring in. One portfolio can have grown past its share of the
    account (coins, between two of their checks) while another still plans with its full share: T-bills are then bought for less first,
    the other purchases in proportion after that. `cash` is below zero when a sale of the last list was left out: that is made up first."""
    short = sum(o["amount"] * (1 if o["side"] == "buy" else -1) for o in out if o["amount"]) - cash
    if short < 1:
        return out
    buys = [o for o in out if o["side"] == "buy" and o["amount"]]
    for group in ([o for o in buys if o["symbol"] in BILLS], [o for o in buys if o["symbol"] not in BILLS]):
        total = sum(o["amount"] for o in group)
        if short <= 0 or not total:
            continue
        keep = max(0.0, 1 - short / total)
        short -= total
        for o in group:
            step = 1 if whole and o["market"] != "crypto" else 1e-6 if o["market"] == "crypto" else 1e-4
            o["qty"] = round(math.floor(o["qty"] * keep / step + 1e-6) * step, 6)
            o["amount"] = round(o["qty"] * o["price"], 2)
    return [o for o in out if o["side"] == "sell" or o["amount"] is None or o["amount"] >= MIN_ORDER_USD]


def orders(conn, store: BarStore, live: dict[tuple[str, str], dict] | None = None) -> list[dict]:
    """The trades still to place, sells first. `live` prices replace the last close when given."""
    rows, live = trades(conn), live or {}
    capital = capital_now(conn, store)
    targets = _targets(conn, store, capital)
    usual = {(t["market"], t["symbol"]): t["close"] for t in targets}
    live = {k: q for k, q in live.items() if k not in usual or _possible(k[0], q["price"], usual[k])}
    on = {t["key"]: t["rebalanced_on"] for t in targets}
    decided = _decided(conn, targets, capital)
    where = {(t["key"], t["symbol"]): t["market"] for t in rows}         # a holding that left the plan
    priced = [t | {"close": live.get((t["market"], t["symbol"]), {}).get("price") or t["close"]}
              | ({"band_usd": 0.0 if t["symbol"] in decided[t["key"]] else math.inf} if t["key"] in decided else {}) for t in targets]
    out = []
    for o in plan_orders(_whole(priced), holdings(rows), _done(rows), get_param("account.whole_shares"))[0]:
        if o["key"] in decided and o["symbol"] not in decided[o["key"]]:
            continue
        k = (where.get((o["key"], o["symbol"]), o["market"]), o["symbol"])
        us = stands_for(o["symbol"]) if k[0] == "europe" else None
        price = o["planned"] or live.get(k, {}).get("price") or _last_close(store, *k)
        out.append({"key": o["key"], "portfolio": NAMES[o["key"]], "symbol": o["symbol"], "market": k[0],
                    "side": o["order"]["side"], "qty": abs(o["delta"]), "price": price,
                    "amount": round(abs(o["delta"]) * price, 2) if price else None, "rebalance": on[o["key"]],
                    "live_at": live.get(k, {}).get("at"), "stands_for": us, "name": EUROPEAN[us].name if us else None,
                    "isin": EUROPEAN[us].isin if us else None})
    last = {k: float(s.iloc[-1]) for k, s in _closes(rows, store).items()}
    return _affordable(out, capital - sum(t["qty"] * last[(t["market"], t["symbol"])] for t in rows), get_param("account.whole_shares"))


def wanted_symbols(conn, store: BarStore) -> list[tuple[str, str]]:
    """Every symbol a list of orders could name, for the live prices."""
    held = {(t["market"], t["symbol"]) for t in trades(conn)}
    asked = {(t["market"], t["symbol"]) for t in _targets(conn, store, capital_now(conn, store))
             if t["amount"] > 0 or t["symbol"] in BILLS}                       # with whole shares, T-bills take what is left
    return sorted(asked | held)


def record(conn, store: BarStore, fills: list[dict], traded_on: date) -> int:
    """Save the trades you placed, at your quantity and price. Returns how many."""
    rows = trades(conn)
    done, held = _done(rows), holdings(rows)
    targets = _targets(conn, store, capital_now(conn, store))
    on = {t["key"]: t["rebalanced_on"] for t in targets}
    market = {(t["key"], t["symbol"]): t["market"] for t in [*rows, *targets]}
    batch = datetime.now(UTC).isoformat()
    lines = []
    for f in fills:
        k = (f["key"], f["symbol"])
        if k not in market or f["key"] not in on or done.get(f["key"]) == on[f["key"]]:
            raise ValueError(f"{f['symbol']} is not on the list of trades any more: reload the page")
        if f["side"] == "sell" and f["qty"] > held.get(k, 0.0) * 1.000001:
            raise ValueError(f"You hold {held.get(k, 0.0):g} {f['symbol']} in this portfolio, less than the {f['qty']:g} sold")
        qty = f["qty"] if f["side"] == "buy" else -f["qty"]
        lines.append((batch, *k, market[k], qty, f["price"], traded_on.isoformat(), on[f["key"]], f["price"], qty))
    conn.executemany("INSERT INTO my_portfolio_trades(batch, key, symbol, market, qty, price, traded_on, rebalance, paid_price, paid_qty)"
                     " VALUES (?,?,?,?,?,?,?,?,?,?)", lines)
    conn.commit()
    return len(lines)


def undo(conn) -> int:
    """Take back the last confirmed list. Returns how many trades were removed."""
    _table(conn)
    conn.execute("DELETE FROM settings WHERE key LIKE 'meta.my_check.%'")          # decided with those trades in hand
    n = conn.execute("DELETE FROM my_portfolio_trades WHERE batch = (SELECT max(batch) FROM my_portfolio_trades)").rowcount
    conn.commit()
    return n


def rescale(conn, market: str, symbol: str, factor: float, day: date) -> None:
    """Keep the trades from before `day` on the price history's new scale: a dividend lowers what you paid (that is how it counts as
    profit, T-bill interest included); a split also changes the number of shares."""
    _table(conn)
    conn.execute("UPDATE my_portfolio_trades SET price=price*?, qty=qty/? WHERE market=? AND symbol=? AND traded_on < ?",
                 (factor, factor if is_split(factor) else 1.0, market, symbol, day.isoformat()))
    conn.commit()


def as_positions(rows: list[dict]) -> list[dict]:
    """The trades in the shape the account curve reads: a sale is the mirror of a purchase, so the profit adds up."""
    left = holdings(rows)
    return [{"id": -t["id"], "symbol": t["symbol"], "market": "stocks" if t["market"] == "europe" else t["market"], "direction": "long" if t["qty"] > 0 else "short",
             "opened_at": t["traded_on"], "entry": t["price"], "qty": abs(t["qty"]), "status": "open",
             "group": (t["key"], t["symbol"]), "held": (t["key"], t["symbol"]) in left} for t in rows]


def grouped(contributions: list[dict], positions: list[dict]) -> list[dict]:
    """One line per holding instead of one per trade."""
    group = {p["id"]: p for p in positions if p.get("group")}
    out, seen = [], {}
    for c in contributions:
        p = group.get(c["id"])
        if p is None:
            out.append(c)
        elif p["group"] in seen:
            line = seen[p["group"]]
            line["day_change"], line["total"] = round(line["day_change"] + c["day_change"], 2), round(line["total"] + c["total"], 2)
        else:
            seen[p["group"]] = line = c | {"status": "open" if p["held"] else "closed", "portfolio": NAMES[p["group"][0]]}
            out.append(line)
    return sorted(out, key=lambda x: (-abs(x["day_change"]), -abs(x["total"])))


def held_now(conn, store: BarStore) -> list[dict]:
    """What you hold, its value and what each holding has made so far (its earlier sales included)."""
    rows = trades(conn)
    last = {k: float(s.iloc[-1]) for k, s in _closes(rows, store).items()}
    out = []
    for (key, symbol), qty in sorted(holdings(rows).items()):
        mine = [t for t in rows if t["symbol"] == symbol and t["key"] == key]
        price = last[(mine[0]["market"], symbol)]
        out.append({"key": key, "portfolio": NAMES[key], "symbol": symbol, "market": mine[0]["market"], "qty": round(qty, 6), "price": price,
                    "value": round(qty * price, 2), "profit": round(sum(t["qty"] * (price - t["price"]) for t in mine), 2),
                    "stands_for": stands_for(symbol) if mine[0]["market"] == "europe" else None})
    return out


def closes_for(rows: list[dict], store: BarStore) -> dict[int, pd.Series]:
    series = _closes(rows, store)
    return {-t["id"]: series[(t["market"], t["symbol"])] for t in rows}
