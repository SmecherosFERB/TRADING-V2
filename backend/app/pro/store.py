"""Crypto Pro database: its bots, each with its own state (settings, simulation, signals, chart) plus a permanent
archive of every simulated trade and signal. A separate SQLite file — the main app's database is never touched."""
from __future__ import annotations

import json
import re
import secrets
import sqlite3
import threading
import time
from datetime import UTC, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from app.pro.presets import PAGE_SETTINGS_VERSION, PRESETS

KEYS = ("settings", "sim", "signals", "view")  # view = selected coin, timeframe, paused/running
BRAIN_ALIVE_SECONDS = 60
SMALL_SAMPLE = 20  # fewer closed trades than this in a group: too few to judge
LEGACY_BOT = "main"  # the single Crypto Pro from before bots existed becomes this bot

SCHEMA = """
CREATE TABLE IF NOT EXISTS bots (
  id TEXT PRIMARY KEY, name TEXT NOT NULL, preset TEXT NOT NULL, enabled INTEGER NOT NULL DEFAULT 1,
  created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS bot_state (
  bot TEXT NOT NULL, key TEXT NOT NULL, json TEXT NOT NULL, updated_at TEXT NOT NULL,
  version INTEGER NOT NULL DEFAULT 0, source TEXT NOT NULL DEFAULT '', PRIMARY KEY (bot, key)
);
CREATE TABLE IF NOT EXISTS bot_trades (
  bot TEXT NOT NULL, id TEXT NOT NULL, exit_time INTEGER NOT NULL, partial INTEGER NOT NULL,
  symbol TEXT, interval TEXT, direction INTEGER, leverage REAL, manual INTEGER,
  entry_price REAL, entry_time INTEGER, exit_price REAL, reason TEXT, size REAL, margin REAL,
  fee REAL, pnl REAL, trade_pnl REAL, pnl_pct REAL, balance_after REAL, raw TEXT NOT NULL, saved_at TEXT NOT NULL,
  PRIMARY KEY (bot, id, exit_time, partial)
);
CREATE INDEX IF NOT EXISTS bot_trades_exit ON bot_trades(bot, exit_time);
CREATE TABLE IF NOT EXISTS bot_signals (
  bot TEXT NOT NULL, id TEXT NOT NULL, symbol TEXT, interval TEXT, decision TEXT, direction INTEGER,
  entry_price REAL, entry_time INTEGER, sl REAL, tp1 REAL, tp2 REAL, confidence REAL, score REAL, status TEXT,
  exit_price REAL, exit_time INTEGER, exit_reason TEXT, raw TEXT NOT NULL, saved_at TEXT NOT NULL,
  PRIMARY KEY (bot, id)
);
CREATE TABLE IF NOT EXISTS bot_brain (bot TEXT PRIMARY KEY, last_seen REAL NOT NULL, info TEXT NOT NULL);
"""
TRADE_COLS = ("id, exit_time, partial, symbol, interval, direction, leverage, manual, entry_price, entry_time, "
              "exit_price, reason, size, margin, fee, pnl, trade_pnl, pnl_pct, balance_after, raw, saved_at")
SIGNAL_COLS = ("id, symbol, interval, decision, direction, entry_price, entry_time, sl, tp1, tp2, confidence, score, "
               "status, exit_price, exit_time, exit_reason, raw, saved_at")


def _now() -> str:
    return datetime.now(UTC).isoformat()


def _slug(name: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:24].strip("-")
    return f"{s or 'bot'}-{secrets.token_hex(2)}"


class UnknownBot(KeyError):
    pass


class ProStore:
    """Every bot is a separate Crypto Pro: its own settings, simulation (balance, position, history), signals,
    heartbeat and archive. Bots never read or change each other's rows."""

    def __init__(self, path: Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        with self._conn() as c:
            c.executescript(SCHEMA)
            self._migrate_single_app(c)

    def _conn(self) -> sqlite3.Connection:
        c = sqlite3.connect(self.path, timeout=10)
        c.row_factory = sqlite3.Row
        c.execute("PRAGMA journal_mode=WAL")
        return c

    @staticmethod
    def _migrate_single_app(c: sqlite3.Connection) -> None:
        """Databases from before bots: the one Crypto Pro becomes bot "main" ("Crypto Pro"), nothing is lost."""
        tables = {r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if "state" not in tables:
            return
        has_data = c.execute("SELECT COUNT(*) FROM state").fetchone()[0] or (
            "trades" in tables and c.execute("SELECT COUNT(*) FROM trades").fetchone()[0])
        if has_data and not c.execute("SELECT 1 FROM bots WHERE id=?", (LEGACY_BOT,)).fetchone():
            c.execute("INSERT INTO bots(id, name, preset, enabled, created_at) VALUES (?,?,?,?,?)",
                      (LEGACY_BOT, "Crypto Pro", "default", 1, _now()))
            cols = {r[1] for r in c.execute("PRAGMA table_info(state)")}
            ver = "version, source" if "version" in cols else "0, ''"
            c.execute(f"INSERT OR IGNORE INTO bot_state(bot, key, json, updated_at, version, source) "  # noqa: S608
                      f"SELECT ?, key, json, updated_at, {ver} FROM state", (LEGACY_BOT,))
            if "trades" in tables:
                c.execute(f"INSERT OR IGNORE INTO bot_trades(bot, {TRADE_COLS}) SELECT ?, {TRADE_COLS} FROM trades",  # noqa: S608
                          (LEGACY_BOT,))
            if "signals" in tables:
                c.execute(f"INSERT OR IGNORE INTO bot_signals(bot, {SIGNAL_COLS}) SELECT ?, {SIGNAL_COLS} FROM signals",  # noqa: S608
                          (LEGACY_BOT,))
        for t in ("state", "trades", "signals", "brain"):
            c.execute(f"DROP TABLE IF EXISTS {t}")

    # ---- bots ---------------------------------------------------------------------------------------------
    def list_bots(self) -> list[dict]:
        with self._conn() as c:
            return [dict(r) | {"enabled": bool(r["enabled"])}
                    for r in c.execute("SELECT * FROM bots ORDER BY created_at, id")]

    def get_bot(self, bot: str) -> dict:
        with self._conn() as c:
            r = c.execute("SELECT * FROM bots WHERE id=?", (bot,)).fetchone()
        if r is None:
            raise UnknownBot(bot)
        return dict(r) | {"enabled": bool(r["enabled"])}

    def create_bot(self, name: str, preset: str = "default", copy_from: str | None = None) -> dict:
        """A new bot starts from a preset (or another bot's settings and chart) with a fresh paper account."""
        if preset not in PRESETS:
            raise KeyError(preset)
        p = PRESETS[preset]
        settings = {**p["settings"], "_v": PAGE_SETTINGS_VERSION}
        view = dict(p["view"])
        balance = p["start_balance"]
        if copy_from:
            src = self.get_state(copy_from)  # raises UnknownBot
            settings = src.get("settings") or settings
            view = src.get("view") or view
            balance = (settings.get("startBalance") if isinstance(settings, dict) else None) or balance
        bot = _slug(name)
        with self._lock, self._conn() as c:
            c.execute("INSERT INTO bots(id, name, preset, enabled, created_at) VALUES (?,?,?,?,?)",
                      (bot, name.strip()[:60] or "Bot", preset, 1, _now()))
        self.save_state(bot, "settings", settings, "server")
        self.save_state(bot, "view", view, "server")
        self.save_state(bot, "sim", {"balance": balance, "position": None, "history": [], "netDeposits": 0,
                                     "riskResetAt": 0}, "server")
        return self.get_bot(bot)

    def update_bot(self, bot: str, name: str | None = None, enabled: bool | None = None) -> dict:
        self.get_bot(bot)
        with self._lock, self._conn() as c:
            if name is not None and name.strip():
                c.execute("UPDATE bots SET name=? WHERE id=?", (name.strip()[:60], bot))
            if enabled is not None:
                c.execute("UPDATE bots SET enabled=? WHERE id=?", (int(enabled), bot))
        return self.get_bot(bot)

    def delete_bot(self, bot: str) -> None:
        """Deletes the bot and everything it saved (its trades and stats too)."""
        self.get_bot(bot)
        with self._lock, self._conn() as c:
            for t in ("bot_state", "bot_trades", "bot_signals", "bot_brain"):
                c.execute(f"DELETE FROM {t} WHERE bot=?", (bot,))  # noqa: S608
            c.execute("DELETE FROM bots WHERE id=?", (bot,))

    def bot_summaries(self) -> list[dict]:
        """Every bot with its chart, balance, open position, heartbeat and results — for the compare table."""
        out = []
        for b in self.list_bots():
            st = self.get_state(b["id"])
            sim, view = st.get("sim") or {}, st.get("view") or {}
            pos = sim.get("position") if isinstance(sim, dict) else None
            bd = self.breakdown(b["id"])["summary"]
            out.append(b | {
                "coin": view.get("coin"), "tf": view.get("tf"), "running": view.get("running", True),
                "balance": sim.get("balance") if isinstance(sim, dict) else None,
                "position": {"symbol": pos.get("symbol"), "direction": pos.get("direction")} if isinstance(pos, dict) else None,
                "brain": self.brain_status(b["id"]),
                "stats": {k: bd[k] for k in ("n", "win_rate", "breakeven_win_rate", "total_pnl", "expectancy",
                                             "profit_factor", "max_drawdown", "total_fees")},
            })
        return out

    # ---- state ------------------------------------------------------------------------------------------
    def save_state(self, bot: str, key: str, value, source: str = "browser") -> int:
        """Store one of the bot's own saves with a new version number and who made it ("brain", "viewer",
        "browser" or "server"); the simulation and signal lists are also archived row by row. Returns the version."""
        if key not in KEYS:
            raise KeyError(key)
        self.get_bot(bot)
        with self._lock, self._conn() as c:
            version = c.execute("SELECT COALESCE(MAX(version), 0) + 1 FROM bot_state WHERE bot=?", (bot,)).fetchone()[0]
            c.execute("INSERT OR REPLACE INTO bot_state(bot, key, json, updated_at, version, source) VALUES (?,?,?,?,?,?)",
                      (bot, key, json.dumps(value), _now(), version, source[:20]))
            if key == "sim" and isinstance(value, dict):
                for t in value.get("history") or []:
                    self._upsert_trade(c, bot, t)
            if key == "signals" and isinstance(value, list):
                for s in value:
                    self._upsert_signal(c, bot, s)
        return version

    def versions(self, bot: str) -> dict:
        self.get_bot(bot)
        with self._conn() as c:
            return {r["key"]: {"version": r["version"], "source": r["source"]}
                    for r in c.execute("SELECT key, version, source FROM bot_state WHERE bot=?", (bot,))}

    def get_state(self, bot: str) -> dict:
        self.get_bot(bot)
        with self._conn() as c:
            return {r["key"]: json.loads(r["json"])
                    for r in c.execute("SELECT key, json FROM bot_state WHERE bot=?", (bot,))}

    # ---- the always-on brain ------------------------------------------------------------------------------
    def heartbeat(self, bot: str, info: dict) -> None:
        self.get_bot(bot)
        with self._lock, self._conn() as c:
            c.execute("INSERT OR REPLACE INTO bot_brain(bot, last_seen, info) VALUES (?, ?, ?)",
                      (bot, time.time(), json.dumps(info)))

    def brain_status(self, bot: str) -> dict:
        with self._conn() as c:
            r = c.execute("SELECT last_seen, info FROM bot_brain WHERE bot=?", (bot,)).fetchone()
        if r is None:
            return {"alive": False, "seconds_ago": None, "last_seen": None, "info": None}
        age = time.time() - r["last_seen"]
        return {"alive": age <= BRAIN_ALIVE_SECONDS, "seconds_ago": round(age, 1),
                "last_seen": datetime.fromtimestamp(r["last_seen"], UTC).isoformat(), "info": json.loads(r["info"])}

    @staticmethod
    def _upsert_trade(c: sqlite3.Connection, bot: str, t: dict) -> None:
        if not isinstance(t, dict) or not t.get("id") or t.get("exitTime") is None:
            return
        c.execute(
            f"INSERT OR REPLACE INTO bot_trades(bot, {TRADE_COLS}) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",  # noqa: S608
            (bot, str(t["id"]), int(t["exitTime"]), int(bool(t.get("partial"))), t.get("symbol"), t.get("interval"),
             t.get("direction"), t.get("leverage"), int(bool(t.get("manual"))), t.get("entryPrice"), t.get("entryTime"),
             t.get("exitPrice"), t.get("reason"), t.get("size"), t.get("margin"), t.get("fee"), t.get("pnl"),
             t.get("tradePnl", t.get("pnl")), t.get("pnlPct"), t.get("balanceAfter"), json.dumps(t), _now()))

    @staticmethod
    def _upsert_signal(c: sqlite3.Connection, bot: str, s: dict) -> None:
        if not isinstance(s, dict) or not s.get("id"):
            return
        c.execute(
            f"INSERT OR REPLACE INTO bot_signals(bot, {SIGNAL_COLS}) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",  # noqa: S608
            (bot, str(s["id"]), s.get("symbol"), s.get("interval"), s.get("decision"), s.get("direction"),
             s.get("entryPrice"), s.get("entryTime"), s.get("sl"), s.get("tp1"), s.get("tp2"), s.get("confidence"),
             s.get("score"), s.get("status"), s.get("exitPrice"), s.get("exitTime"), s.get("exitReason"),
             json.dumps(s), _now()))

    # ---- reading ----------------------------------------------------------------------------------------
    def list_trades(self, bot: str, limit: int = 500, offset: int = 0, include_partial: bool = False) -> list[dict]:
        self.get_bot(bot)
        where = "WHERE bot=?" if include_partial else "WHERE bot=? AND partial = 0"
        with self._conn() as c:
            rows = c.execute(f"SELECT * FROM bot_trades {where} ORDER BY exit_time DESC LIMIT ? OFFSET ?",  # noqa: S608
                             (bot, limit, offset)).fetchall()
        return [{k: r[k] for k in r.keys() if k not in ("raw", "bot")} for r in rows]

    def list_signals(self, bot: str, limit: int = 500) -> list[dict]:
        self.get_bot(bot)
        with self._conn() as c:
            rows = c.execute("SELECT * FROM bot_signals WHERE bot=? ORDER BY entry_time DESC LIMIT ?", (bot, limit)).fetchall()
        return [{k: r[k] for k in r.keys() if k not in ("raw", "bot")} for r in rows]

    def stats(self, bot: str) -> dict:
        self.get_bot(bot)
        with self._conn() as c:
            rows = c.execute("SELECT trade_pnl FROM bot_trades WHERE bot=? AND partial = 0 ORDER BY exit_time",
                             (bot,)).fetchall()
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

    def breakdown(self, bot: str, tz: str = "Europe/Bucharest") -> dict:
        """What works and what doesn't: the closed trades summed up, then split by coin, side, time of day, exit
        reason, signal confidence, market regime at entry and how the trade was opened. Groups under SMALL_SAMPLE
        trades are flagged: too few to judge."""
        with self._conn() as c:
            rows = c.execute("SELECT raw FROM bot_trades WHERE bot=? AND partial = 0 ORDER BY exit_time", (bot,)).fetchall()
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
        summary["max_drawdown"] = self.stats(bot)["max_drawdown"]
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
