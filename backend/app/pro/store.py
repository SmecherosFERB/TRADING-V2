"""Crypto Pro database: the app's state (settings, simulation, signals) plus a permanent archive of every simulated
trade and signal. A separate SQLite file — the main app's database is never touched."""
from __future__ import annotations

import json
import sqlite3
import threading
import time
from datetime import UTC, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

KEYS = ("settings", "sim", "signals", "view")  # view = selected coin, timeframe, paused/running
BRAIN_ALIVE_SECONDS = 60
SMALL_SAMPLE = 20  # fewer closed trades than this in a group: too few to judge

SCHEMA = """
CREATE TABLE IF NOT EXISTS state (key TEXT PRIMARY KEY, json TEXT NOT NULL, updated_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS trades (
  id TEXT NOT NULL, exit_time INTEGER NOT NULL, partial INTEGER NOT NULL,
  symbol TEXT, interval TEXT, direction INTEGER, leverage REAL, manual INTEGER,
  entry_price REAL, entry_time INTEGER, exit_price REAL, reason TEXT, size REAL, margin REAL,
  fee REAL, pnl REAL, trade_pnl REAL, pnl_pct REAL, balance_after REAL, raw TEXT NOT NULL, saved_at TEXT NOT NULL,
  PRIMARY KEY (id, exit_time, partial)
);
CREATE TABLE IF NOT EXISTS signals (
  id TEXT PRIMARY KEY, symbol TEXT, interval TEXT, decision TEXT, direction INTEGER, entry_price REAL,
  entry_time INTEGER, sl REAL, tp1 REAL, tp2 REAL, confidence REAL, score REAL, status TEXT, exit_price REAL,
  exit_time INTEGER, exit_reason TEXT, raw TEXT NOT NULL, saved_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS trades_exit ON trades(exit_time);
CREATE TABLE IF NOT EXISTS brain (id INTEGER PRIMARY KEY CHECK (id = 1), last_seen REAL NOT NULL, info TEXT NOT NULL);
"""


def _now() -> str:
    return datetime.now(UTC).isoformat()


class ProStore:
    def __init__(self, path: Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        with self._conn() as c:
            c.executescript(SCHEMA)
            cols = {r[1] for r in c.execute("PRAGMA table_info(state)")}
            if "version" not in cols:  # databases created before the always-on brain
                c.execute("ALTER TABLE state ADD COLUMN version INTEGER NOT NULL DEFAULT 0")
                c.execute("ALTER TABLE state ADD COLUMN source TEXT NOT NULL DEFAULT ''")

    def _conn(self) -> sqlite3.Connection:
        c = sqlite3.connect(self.path, timeout=10)
        c.row_factory = sqlite3.Row
        c.execute("PRAGMA journal_mode=WAL")
        return c

    # ---- state ------------------------------------------------------------------------------------------
    def save_state(self, key: str, value, source: str = "browser") -> int:
        """Store one of the app's own saves with a new version number and who made it ("brain", "viewer" or
        "browser"); the simulation and signal lists are also archived row by row. Returns the version."""
        if key not in KEYS:
            raise KeyError(key)
        with self._lock, self._conn() as c:
            version = c.execute("SELECT COALESCE(MAX(version), 0) + 1 FROM state").fetchone()[0]
            c.execute("INSERT OR REPLACE INTO state(key, json, updated_at, version, source) VALUES (?,?,?,?,?)",
                      (key, json.dumps(value), _now(), version, source[:20]))
            if key == "sim" and isinstance(value, dict):
                for t in value.get("history") or []:
                    self._upsert_trade(c, t)
            if key == "signals" and isinstance(value, list):
                for s in value:
                    self._upsert_signal(c, s)
        return version

    def versions(self) -> dict:
        with self._conn() as c:
            return {r["key"]: {"version": r["version"], "source": r["source"]}
                    for r in c.execute("SELECT key, version, source FROM state")}

    # ---- the always-on brain ------------------------------------------------------------------------------
    def heartbeat(self, info: dict) -> None:
        with self._lock, self._conn() as c:
            c.execute("INSERT OR REPLACE INTO brain(id, last_seen, info) VALUES (1, ?, ?)", (time.time(), json.dumps(info)))

    def brain_status(self) -> dict:
        with self._conn() as c:
            r = c.execute("SELECT last_seen, info FROM brain WHERE id = 1").fetchone()
        if r is None:
            return {"alive": False, "last_seen": None, "info": None}
        age = time.time() - r["last_seen"]
        return {"alive": age <= BRAIN_ALIVE_SECONDS, "seconds_ago": round(age, 1),
                "last_seen": datetime.fromtimestamp(r["last_seen"], UTC).isoformat(), "info": json.loads(r["info"])}

    def get_state(self) -> dict:
        with self._conn() as c:
            return {r["key"]: json.loads(r["json"]) for r in c.execute("SELECT key, json FROM state")}

    @staticmethod
    def _upsert_trade(c: sqlite3.Connection, t: dict) -> None:
        if not isinstance(t, dict) or not t.get("id") or t.get("exitTime") is None:
            return
        c.execute(
            "INSERT OR REPLACE INTO trades(id, exit_time, partial, symbol, interval, direction, leverage, manual, "
            "entry_price, entry_time, exit_price, reason, size, margin, fee, pnl, trade_pnl, pnl_pct, balance_after, "
            "raw, saved_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (str(t["id"]), int(t["exitTime"]), int(bool(t.get("partial"))), t.get("symbol"), t.get("interval"),
             t.get("direction"), t.get("leverage"), int(bool(t.get("manual"))), t.get("entryPrice"), t.get("entryTime"),
             t.get("exitPrice"), t.get("reason"), t.get("size"), t.get("margin"), t.get("fee"), t.get("pnl"),
             t.get("tradePnl", t.get("pnl")), t.get("pnlPct"), t.get("balanceAfter"), json.dumps(t), _now()))

    @staticmethod
    def _upsert_signal(c: sqlite3.Connection, s: dict) -> None:
        if not isinstance(s, dict) or not s.get("id"):
            return
        c.execute(
            "INSERT OR REPLACE INTO signals(id, symbol, interval, decision, direction, entry_price, entry_time, sl, tp1, "
            "tp2, confidence, score, status, exit_price, exit_time, exit_reason, raw, saved_at) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (str(s["id"]), s.get("symbol"), s.get("interval"), s.get("decision"), s.get("direction"),
             s.get("entryPrice"), s.get("entryTime"), s.get("sl"), s.get("tp1"), s.get("tp2"), s.get("confidence"),
             s.get("score"), s.get("status"), s.get("exitPrice"), s.get("exitTime"), s.get("exitReason"),
             json.dumps(s), _now()))

    # ---- reading ----------------------------------------------------------------------------------------
    def list_trades(self, limit: int = 500, offset: int = 0, include_partial: bool = False) -> list[dict]:
        where = "" if include_partial else "WHERE partial = 0"
        with self._conn() as c:
            rows = c.execute(f"SELECT * FROM trades {where} ORDER BY exit_time DESC LIMIT ? OFFSET ?",  # noqa: S608
                             (limit, offset)).fetchall()
        return [{k: r[k] for k in r.keys() if k != "raw"} for r in rows]

    def list_signals(self, limit: int = 500) -> list[dict]:
        with self._conn() as c:
            rows = c.execute("SELECT * FROM signals ORDER BY entry_time DESC LIMIT ?", (limit,)).fetchall()
        return [{k: r[k] for k in r.keys() if k != "raw"} for r in rows]

    def stats(self) -> dict:
        with self._conn() as c:
            rows = c.execute("SELECT trade_pnl, pnl_pct FROM trades WHERE partial = 0 ORDER BY exit_time").fetchall()
        pnls = [r["trade_pnl"] or 0.0 for r in rows]
        n = len(pnls)
        cum = peak = dd = 0.0
        for p in pnls:
            cum += p
            peak = max(peak, cum)
            dd = min(dd, cum - peak)
        wins = [p for p in pnls if p > 0]
        losses = [-p for p in pnls if p < 0]
        return {"n": n, "wins": len(wins), "win_rate": len(wins) / n if n else None, "total_pnl": round(sum(pnls), 4),
                "avg_pnl": sum(pnls) / n if n else None, "max_drawdown": round(dd, 4),
                "profit_factor": sum(wins) / sum(losses) if losses else None}

    def breakdown(self, tz: str = "Europe/Bucharest") -> dict:
        """What works and what doesn't: the closed trades summed up, then split by coin, side, time of day, exit
        reason, signal confidence, market regime at entry and how the trade was opened. Groups under SMALL_SAMPLE
        trades are flagged: too few to judge."""
        with self._conn() as c:
            rows = c.execute("SELECT raw FROM trades WHERE partial = 0 ORDER BY exit_time").fetchall()
        trades = [json.loads(r["raw"]) for r in rows]
        zone = ZoneInfo(tz)

        def pnl(t):
            return float(t.get("tradePnl", t.get("pnl")) or 0.0)

        def r_mult(t):
            risk = t.get("riskAmt")
            return pnl(t) / risk if isinstance(risk, int | float) and risk > 0 else None

        def hour_block(t):
            h = datetime.fromtimestamp(t["entryTime"] / 1000, zone).hour // 4 * 4
            return f"{h:02d}–{h + 4:02d}"

        def conf_bucket(t):
            cf = t.get("confidence")
            if not isinstance(cf, int | float):
                return "unknown"
            return "under 55%" if cf < 55 else "55–65%" if cf < 65 else "65–75%" if cf < 75 else "75%+"

        def mode(t):
            return "Manual" if t.get("manual") else "Multi-coin scan" if t.get("scan") else "Single coin"

        keys = {
            "coin": lambda t: str(t.get("symbol") or "?").removesuffix("USDT"),
            "side": lambda t: "Long" if (t.get("direction") or 0) > 0 else "Short",
            "hour": hour_block,
            "reason": lambda t: str(t.get("reason") or "?"),
            "confidence": conf_bucket,
            "regime": lambda t: str(t.get("regime") or "unknown"),
            "mode": mode,
        }
        conf_order = ["under 55%", "55–65%", "65–75%", "75%+", "unknown"]
        groups = {}
        for name, key in keys.items():
            buckets: dict[str, list] = {}
            for t in trades:
                buckets.setdefault(key(t), []).append(t)
            out = [{"key": k, **_summary(v, pnl, r_mult)} for k, v in buckets.items()]
            for row in out:
                row["small"] = row["n"] < SMALL_SAMPLE
            if name == "hour":
                out.sort(key=lambda r: r["key"])
            elif name == "confidence":
                out.sort(key=lambda r: conf_order.index(r["key"]))
            else:  # the rest by number of trades
                out.sort(key=lambda r: (-r["n"], r["key"]))
            groups[name] = out
        summary = _summary(trades, pnl, r_mult)
        summary["total_fees"] = round(sum(float(t.get("fee") or 0) for t in trades), 4)
        summary["max_drawdown"] = self.stats()["max_drawdown"]
        return {"summary": summary, "groups": groups, "small_sample": SMALL_SAMPLE}


def _summary(trades: list[dict], pnl, r_mult) -> dict:
    pnls = [pnl(t) for t in trades]
    n = len(pnls)
    wins = [p for p in pnls if p > 0]
    losses = [-p for p in pnls if p < 0]
    avg_win = sum(wins) / len(wins) if wins else None
    avg_loss = sum(losses) / len(losses) if losses else None
    rs = [r for r in (r_mult(t) for t in trades) if r is not None]
    return {
        "n": n, "wins": len(wins), "win_rate": len(wins) / n if n else None,
        "total_pnl": round(sum(pnls), 4), "avg_pnl": sum(pnls) / n if n else None,
        "expectancy": sum(pnls) / n if n else None,
        "avg_win": avg_win, "avg_loss": avg_loss,
        # the win rate at which this payoff breaks even: below it the strategy loses money
        "breakeven_win_rate": avg_loss / (avg_win + avg_loss) if avg_win and avg_loss else None,
        "profit_factor": sum(wins) / sum(losses) if losses else None,
        "avg_r": sum(rs) / len(rs) if rs else None, "n_r": len(rs),
    }
