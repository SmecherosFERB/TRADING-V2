"""SQLite persistence (stdlib sqlite3). One connection per thread."""
from __future__ import annotations

import dataclasses
import json
import sqlite3
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

from app.config import load_defaults
from app.models import OddsResult, RegimeResult, Signal, TradeOutcome

SCHEMA = """
CREATE TABLE IF NOT EXISTS runs(
  id INTEGER PRIMARY KEY AUTOINCREMENT, market TEXT NOT NULL, started_at TEXT NOT NULL,
  finished_at TEXT, status TEXT NOT NULL, session_date TEXT, summary_json TEXT);
CREATE TABLE IF NOT EXISTS regimes(
  market TEXT NOT NULL, as_of TEXT NOT NULL, json TEXT NOT NULL, PRIMARY KEY(market, as_of));
CREATE TABLE IF NOT EXISTS signals(
  id INTEGER PRIMARY KEY AUTOINCREMENT, run_id INTEGER, market TEXT NOT NULL, symbol TEXT NOT NULL,
  setup TEXT NOT NULL, signal_date TEXT NOT NULL, status TEXT NOT NULL, score REAL,
  breakdown_json TEXT, entry_type TEXT, entry REAL, stop REAL, target_2r REAL, target_3r REAL,
  qty REAL, risk_amount REAL, position_value REAL, odds_symbol_json TEXT, odds_setup_json TEXT,
  checks_json TEXT, reasons_json TEXT, created_at TEXT, context_json TEXT, vetoed INTEGER DEFAULT 0,
  sizing_json TEXT,
  UNIQUE(market, symbol, setup, signal_date));
CREATE TABLE IF NOT EXISTS sentiment_history(
  market TEXT NOT NULL, symbol TEXT NOT NULL, day TEXT NOT NULL, msgs_per_hour REAL NOT NULL,
  PRIMARY KEY(market, symbol, day));
CREATE TABLE IF NOT EXISTS outcomes(
  signal_id INTEGER PRIMARY KEY REFERENCES signals(id), state TEXT NOT NULL, entry_date TEXT,
  entry_price REAL, exit_date TEXT, exit_price REAL, r REAL, mfe_r REAL, mae_r REAL,
  bars_held INTEGER, updated_at TEXT);
CREATE TABLE IF NOT EXISTS setup_stats(
  market TEXT NOT NULL, setup TEXT NOT NULL, bucket TEXT NOT NULL, json TEXT NOT NULL,
  updated_at TEXT NOT NULL, PRIMARY KEY(market, setup, bucket));
CREATE TABLE IF NOT EXISTS dominance_history(as_of TEXT PRIMARY KEY, value REAL NOT NULL);
CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, json TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS portfolio_decisions(key TEXT NOT NULL, period_end TEXT NOT NULL, decided_on TEXT NOT NULL,
  weights_json TEXT NOT NULL, settings_json TEXT NOT NULL, created_at TEXT NOT NULL, PRIMARY KEY (key, period_end));
CREATE TABLE IF NOT EXISTS alpaca_orders(signal_id INTEGER PRIMARY KEY, symbol TEXT NOT NULL, status TEXT NOT NULL,
  json TEXT NOT NULL, updated_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS logs(
  id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT NOT NULL, level TEXT NOT NULL, logger TEXT,
  message TEXT, market TEXT, run_id INTEGER, traceback TEXT);
CREATE TABLE IF NOT EXISTS events(
  id INTEGER PRIMARY KEY AUTOINCREMENT, market TEXT NOT NULL, symbol TEXT NOT NULL, day TEXT NOT NULL,
  kind TEXT NOT NULL, note TEXT NOT NULL, block INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS events_day ON events(day);
CREATE TABLE IF NOT EXISTS positions(
  id INTEGER PRIMARY KEY AUTOINCREMENT, signal_id INTEGER UNIQUE REFERENCES signals(id), market TEXT NOT NULL,
  symbol TEXT NOT NULL, setup TEXT, sector TEXT, opened_at TEXT NOT NULL, entry REAL NOT NULL, qty REAL NOT NULL,
  initial_stop REAL NOT NULL, stop REAL NOT NULL, target REAL, status TEXT NOT NULL DEFAULT 'open',
  closed_at TEXT, exit_price REAL, note TEXT, created_at TEXT NOT NULL, stop_changed_at TEXT,
  direction TEXT NOT NULL DEFAULT 'long', exit_mode TEXT NOT NULL DEFAULT 'fixed');
CREATE TABLE IF NOT EXISTS names(
    market TEXT NOT NULL, symbol TEXT NOT NULL, name TEXT NOT NULL, updated_at TEXT NOT NULL,
    PRIMARY KEY (market, symbol)
);
CREATE TABLE IF NOT EXISTS position_alerts(
  id INTEGER PRIMARY KEY AUTOINCREMENT, position_id INTEGER NOT NULL REFERENCES positions(id), kind TEXT NOT NULL,
  key TEXT NOT NULL, level TEXT NOT NULL, text TEXT NOT NULL, created_at TEXT NOT NULL,
  dismissed INTEGER NOT NULL DEFAULT 0, UNIQUE(position_id, kind, key));
CREATE TABLE IF NOT EXISTS validation(
  market TEXT NOT NULL, setup TEXT NOT NULL, json TEXT NOT NULL, updated_at TEXT NOT NULL,
  PRIMARY KEY(market, setup));
CREATE TABLE IF NOT EXISTS data_issues(
  run_id INTEGER NOT NULL, market TEXT NOT NULL, symbol TEXT NOT NULL, "check" TEXT NOT NULL,
  severity TEXT NOT NULL, detail TEXT, first_date TEXT);
CREATE INDEX IF NOT EXISTS data_issues_run ON data_issues(market, run_id);
CREATE INDEX IF NOT EXISTS logs_ts ON logs(ts);
CREATE INDEX IF NOT EXISTS logs_run ON logs(run_id);
CREATE TABLE IF NOT EXISTS journal(
  id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT NOT NULL, kind TEXT NOT NULL, signal_id INTEGER,
  payload TEXT NOT NULL, prev_hash TEXT NOT NULL, hash TEXT NOT NULL);
CREATE TRIGGER IF NOT EXISTS journal_no_update BEFORE UPDATE ON journal
  BEGIN SELECT RAISE(ABORT, 'the signal journal is append-only'); END;
CREATE TRIGGER IF NOT EXISTS journal_no_delete BEFORE DELETE ON journal
  BEGIN SELECT RAISE(ABORT, 'the signal journal is append-only'); END;
"""
LEVELS = {"DEBUG": 10, "INFO": 20, "WARNING": 30, "ERROR": 40, "CRITICAL": 50}

TRACKED = ("confirmed", "watch")


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def _default(o: Any) -> Any:
    if isinstance(o, (date, datetime)):
        return o.isoformat()
    if dataclasses.is_dataclass(o):
        return dataclasses.asdict(o)
    return str(o)


def dumps(o: Any) -> str:
    if dataclasses.is_dataclass(o):
        o = dataclasses.asdict(o)
    return json.dumps(o, default=_default, ensure_ascii=False)


def _loads(s: str | None) -> Any:
    return None if s is None else json.loads(s)


def connect(path: Path) -> sqlite3.Connection:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, check_same_thread=False, timeout=30)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.executescript(SCHEMA)
    _migrate(conn)
    return conn


def _migrate(conn) -> None:
    """Add columns introduced after the first release to existing databases."""
    cols = {r[1] for r in conn.execute("PRAGMA table_info(signals)")}
    for name, ddl in (("context_json", "TEXT"), ("vetoed", "INTEGER DEFAULT 0"), ("sizing_json", "TEXT"),
                      ("action", "TEXT"), ("exit_mode", "TEXT"), ("direction", "TEXT"), ("odds_used_json", "TEXT")):
        if name not in cols:
            conn.execute(f"ALTER TABLE signals ADD COLUMN {name} {ddl}")
    pcols = {r[1] for r in conn.execute("PRAGMA table_info(positions)")}
    for name, ddl in (("stop_changed_at", "TEXT"), ("direction", "TEXT NOT NULL DEFAULT 'long'"),
                      ("exit_mode", "TEXT NOT NULL DEFAULT 'fixed'")):
        if pcols and name not in pcols:
            conn.execute(f"ALTER TABLE positions ADD COLUMN {name} {ddl}")
    if pcols and "paid_price" not in pcols:             # as you paid it: `entry` and `qty` follow dividends and splits
        conn.execute("ALTER TABLE positions ADD COLUMN paid_price REAL")
        conn.execute("ALTER TABLE positions ADD COLUMN paid_qty REAL")
        conn.execute("UPDATE positions SET paid_price = entry, paid_qty = qty")
    conn.commit()


# ---- runs -----------------------------------------------------------------------------------
def start_run(conn, market: str, session_date: date) -> int:
    cur = conn.execute(
        "INSERT INTO runs(market, started_at, status, session_date) VALUES (?,?, 'running', ?)",
        (market, _now(), session_date.isoformat()),
    )
    conn.commit()
    return int(cur.lastrowid)


def close_interrupted_runs(conn) -> int:
    """At the start: a run that was cut off by a restart would say "running" for ever. The catch-up does it again."""
    cur = conn.execute("UPDATE runs SET finished_at = ?, status = 'failed', summary_json = ? WHERE status = 'running'",
                       (_now(), dumps({"error": "interrupted: the app was restarted"})))
    conn.commit()
    return cur.rowcount


def finish_run(conn, run_id: int, status: str, summary: dict) -> None:
    conn.execute("UPDATE runs SET finished_at=?, status=?, summary_json=? WHERE id=?",
                 (_now(), status, dumps(summary), run_id))
    conn.commit()


def _run_row(r: sqlite3.Row) -> dict:
    d = dict(r)
    d["summary"] = _loads(d.pop("summary_json"))
    return d


def runs_for_session(conn, market: str, session: date) -> int:
    return conn.execute("SELECT COUNT(*) FROM runs WHERE market=? AND session_date=?",
                        (market, session.isoformat())).fetchone()[0]


def last_ok_run(conn, market: str) -> dict | None:
    r = conn.execute("SELECT * FROM runs WHERE market=? AND status='ok' ORDER BY session_date DESC, id DESC "
                     "LIMIT 1", (market,)).fetchone()
    if r is None:
        return None
    d = _run_row(r)
    d["session_date"] = date.fromisoformat(d["session_date"])
    return d


def recent_runs(conn, limit: int = 20) -> list[dict]:
    return [_run_row(r) for r in conn.execute("SELECT * FROM runs ORDER BY id DESC LIMIT ?", (limit,))]


# ---- regimes --------------------------------------------------------------------------------
def save_regime(conn, r: RegimeResult) -> None:
    conn.execute("INSERT OR REPLACE INTO regimes(market, as_of, json) VALUES (?,?,?)",
                 (r.market, r.as_of.isoformat(), dumps(r)))
    conn.commit()


def latest_regime(conn, market: str) -> dict | None:
    r = conn.execute("SELECT json FROM regimes WHERE market=? ORDER BY as_of DESC LIMIT 1",
                     (market,)).fetchone()
    return None if r is None else json.loads(r["json"])


def regime_on(conn, market: str, day) -> dict | None:
    """Latest stored regime with as_of on or before `day`."""
    r = conn.execute("SELECT json FROM regimes WHERE market=? AND as_of<=? ORDER BY as_of DESC LIMIT 1",
                     (market, str(day))).fetchone()
    return None if r is None else json.loads(r["json"])


def regime_zones(conn) -> dict[tuple[str, str], str]:
    return {(r["market"], r["as_of"]): json.loads(r["json"])["zone"]
            for r in conn.execute("SELECT market, as_of, json FROM regimes")}


# ---- signals & outcomes ---------------------------------------------------------------------
def upsert_signal(conn, run_id: int, s: Signal) -> int:
    c, p = s.candidate, s.plan
    vals = dict(
        run_id=run_id, market=c.market, symbol=c.symbol, setup=c.setup,
        signal_date=c.signal_date.isoformat(), status=s.status, score=s.score,
        breakdown_json=dumps(s.breakdown), entry_type=c.entry_type, entry=p.entry, stop=p.stop,
        target_2r=p.target_2r, target_3r=p.target_3r, qty=p.qty, risk_amount=p.risk_amount,
        position_value=p.position_value, odds_symbol_json=dumps(s.odds_symbol),
        odds_setup_json=dumps(s.odds_setup) if s.odds_setup else None,
        checks_json=dumps(c.checks), reasons_json=dumps(s.reasons), created_at=_now(),
        context_json=dumps(s.context) if s.context is not None else None, vetoed=int(bool(s.vetoed)),
        sizing_json=dumps(s.sizing) if s.sizing is not None else None, action=s.action,
        exit_mode=s.exit_mode, direction=s.direction,
        odds_used_json=dumps(s.odds_used) if s.odds_used is not None else None,
    )
    cols = ", ".join(vals)
    qs = ", ".join("?" for _ in vals)
    upd = ", ".join(f"{k}=excluded.{k}" for k in vals if k not in ("market", "symbol", "setup",
                                                                      "signal_date", "created_at"))
    conn.execute(f"INSERT INTO signals({cols}) VALUES ({qs}) "
                 f"ON CONFLICT(market, symbol, setup, signal_date) DO UPDATE SET {upd}",
                 tuple(vals.values()))
    sid = conn.execute("SELECT id FROM signals WHERE market=? AND symbol=? AND setup=? AND signal_date=?",
                       (c.market, c.symbol, c.setup, vals["signal_date"])).fetchone()["id"]
    if s.status in TRACKED or s.vetoed:
        conn.execute("INSERT OR IGNORE INTO outcomes(signal_id, state, bars_held, updated_at) "
                     "VALUES (?, 'pending', 0, ?)", (sid, _now()))
    _journal_once(conn, "signal", int(sid), {
        "market": c.market, "symbol": c.symbol, "setup": c.setup, "signal_date": vals["signal_date"],
        "status": s.status, "action": s.action, "entry_type": c.entry_type, "entry": p.entry, "stop": p.stop,
        "target_2r": p.target_2r, "score": s.score, "vetoed": bool(s.vetoed)})
    conn.commit()
    return int(sid)


# ---- tamper-proof signal journal (design 2026-12-23, G1) --------------------------------------------------------
GENESIS = "0" * 64
JOURNAL_CLOSED = ("target", "stop", "expired", "trail", "not_triggered")


def _entry_hash(prev: str, ts: str, kind: str, signal_id, payload: str) -> str:
    import hashlib
    return hashlib.sha256(f"{prev}|{ts}|{kind}|{signal_id}|{payload}".encode()).hexdigest()


def _journal_once(conn, kind: str, signal_id: int, payload: dict) -> None:
    """Append unless the last entry of this kind for this signal says exactly the same (a re-run, not news)."""
    body = json.dumps(payload, sort_keys=True, default=str)
    last = conn.execute("SELECT payload FROM journal WHERE kind=? AND signal_id=? ORDER BY id DESC LIMIT 1",
                        (kind, signal_id)).fetchone()
    if last is not None and last[0] == body:
        return
    prev = conn.execute("SELECT hash FROM journal ORDER BY id DESC LIMIT 1").fetchone()
    prev_hash = prev[0] if prev else GENESIS
    ts = _now()
    conn.execute("INSERT INTO journal(ts, kind, signal_id, payload, prev_hash, hash) VALUES (?,?,?,?,?,?)",
                 (ts, kind, signal_id, body, prev_hash, _entry_hash(prev_hash, ts, kind, signal_id, body)))


def journal(conn, limit: int | None = None) -> list[dict]:
    sql = "SELECT id, ts, kind, signal_id, payload, prev_hash, hash FROM journal ORDER BY id"
    rows = conn.execute(sql + (f" LIMIT {int(limit)}" if limit else "")).fetchall()
    return [{**dict(r), "payload": json.loads(r["payload"])} for r in rows]


def verify_journal(conn) -> dict:
    """Recompute the chain: every entry's hash from the previous hash and its own content."""
    prev, n, first = GENESIS, 0, None
    for r in conn.execute("SELECT id, ts, kind, signal_id, payload, prev_hash, hash FROM journal ORDER BY id"):
        n += 1
        first = first or r["ts"]
        if r["prev_hash"] != prev or _entry_hash(prev, r["ts"], r["kind"], r["signal_id"], r["payload"]) != r["hash"]:
            return {"ok": False, "n": n, "first": first, "broken_at": r["id"]}
        prev = r["hash"]
    return {"ok": True, "n": n, "first": first, "broken_at": None}


def _signal_row(r: sqlite3.Row) -> dict:
    d = dict(r)
    for k in ("breakdown", "odds_symbol", "odds_setup", "checks", "reasons", "context", "sizing", "odds_used"):
        d[k] = _loads(d.pop(f"{k}_json"))
    d["vetoed"] = bool(d.get("vetoed"))
    d["exit_mode"] = d.get("exit_mode") or "fixed"
    d["direction"] = d.get("direction") or "long"
    d["action"] = d.get("action") or {"confirmed": "buy", "watch": "wait", "no_buy": "skip"}.get(d["status"], "skip")
    outcome_keys = ("state", "entry_date", "entry_price", "exit_date", "exit_price", "r", "mfe_r",
                    "mae_r", "bars_held", "updated_at")
    o = {k: d.pop(f"o_{k}") for k in outcome_keys}
    d["outcome"] = o if o["state"] is not None else None
    return d


_SELECT = """SELECT s.*, o.state o_state, o.entry_date o_entry_date, o.entry_price o_entry_price,
  o.exit_date o_exit_date, o.exit_price o_exit_price, o.r o_r, o.mfe_r o_mfe_r, o.mae_r o_mae_r,
  o.bars_held o_bars_held, o.updated_at o_updated_at
  FROM signals s LEFT JOIN outcomes o ON o.signal_id = s.id"""


def list_signals(conn, market: str | None = None, status: str | None = None,
                 signal_date: date | None = None) -> list[dict]:
    where, args = [], []
    for col, val in (("s.market", market), ("s.status", status),
                     ("s.signal_date", signal_date.isoformat() if signal_date else None)):
        if val is not None:
            where.append(f"{col}=?")
            args.append(val)
    sql = _SELECT + (" WHERE " + " AND ".join(where) if where else "") + " ORDER BY s.score DESC, s.id"
    return [_signal_row(r) for r in conn.execute(sql, args)]


def latest_signal_date(conn, market: str) -> date | None:
    r = conn.execute("SELECT MAX(signal_date) d FROM signals WHERE market=?", (market,)).fetchone()
    return date.fromisoformat(r["d"]) if r and r["d"] else None


def get_signal(conn, signal_id: int) -> dict | None:
    r = conn.execute(_SELECT + " WHERE s.id=?", (signal_id,)).fetchone()
    return None if r is None else _signal_row(r)


def open_outcomes(conn) -> list[dict]:
    rows = conn.execute(
        "SELECT o.signal_id, o.state, s.market, s.symbol, s.signal_date, s.entry_type, s.entry, s.stop, "
        "s.target_2r, COALESCE(s.exit_mode, 'fixed') exit_mode, COALESCE(s.direction, 'long') direction, s.setup "
        "FROM outcomes o JOIN signals s ON s.id = o.signal_id WHERE o.state IN ('pending', 'open')"
    ).fetchall()
    return [dict(r) for r in rows]


def set_signal_earnings(conn, signal_id: int, day: str) -> None:
    """A newer earnings date for a signal still waiting for its entry (read by the earnings guard)."""
    row = conn.execute("SELECT context_json FROM signals WHERE id=?", (signal_id,)).fetchone()
    if row is None:
        return
    ctx = json.loads(row[0]) if row[0] else {}
    if ctx.get("earnings_date") == day:
        return
    ctx["earnings_date"] = day
    conn.execute("UPDATE signals SET context_json=? WHERE id=?", (dumps(ctx), signal_id))
    conn.commit()


def update_outcome(conn, signal_id: int, o: TradeOutcome) -> None:
    if o.state in JOURNAL_CLOSED:
        sig = conn.execute("SELECT symbol, market, setup, signal_date FROM signals WHERE id=?", (signal_id,)).fetchone()
        if sig is not None:
            _journal_once(conn, "outcome", signal_id, {
                **dict(sig), "state": o.state, "entry_date": o.entry_date.isoformat() if o.entry_date else None,
                "entry_price": o.entry_price, "exit_date": o.exit_date.isoformat() if o.exit_date else None,
                "exit_price": o.exit_price, "r": o.r})

    def iso(d):
        return d.isoformat() if d else None

    conn.execute(
        "UPDATE outcomes SET state=?, entry_date=?, entry_price=?, exit_date=?, exit_price=?, r=?, "
        "mfe_r=?, mae_r=?, bars_held=?, updated_at=? WHERE signal_id=?",
        (o.state, iso(o.entry_date), o.entry_price, iso(o.exit_date), o.exit_price, o.r, o.mfe_r,
         o.mae_r, o.bars_held, _now(), signal_id),
    )
    conn.commit()


def rescale_open_signals(conn, market: str, symbol: str, factor: float) -> int:
    """After a split or dividend re-adjustment, move still-tracked signals' price levels to the new scale (the number of
    shares only changes in a split)."""
    from app.store import is_split

    shares = factor if is_split(factor) else 1.0
    ids = [r["id"] for r in conn.execute(
        "SELECT s.id FROM signals s JOIN outcomes o ON o.signal_id = s.id "
        "WHERE s.market=? AND s.symbol=? AND o.state IN ('pending', 'open')", (market, symbol))]
    for sid in ids:
        conn.execute("UPDATE signals SET entry=entry*?, stop=stop*?, target_2r=target_2r*?, "
                     "target_3r=target_3r*?, qty=qty/? WHERE id=?",
                     (factor, factor, factor, factor, shares, sid))
    conn.commit()
    return len(ids)


def closed_outcomes(conn, market: str | None = None, setup: str | None = None) -> list[dict]:
    sql = ("SELECT s.id, s.market, s.setup, s.status, s.vetoed, s.signal_date, o.state, o.r, o.exit_date, "
           "s.sizing_json, s.odds_symbol_json, s.odds_setup_json, s.odds_used_json "
           "FROM outcomes o "
           "JOIN signals s ON s.id = o.signal_id WHERE 1=1")
    args: list = []
    if market:
        sql += " AND s.market=?"
        args.append(market)
    if setup:
        sql += " AND s.setup=?"
        args.append(setup)
    out = []
    for r in conn.execute(sql + " ORDER BY o.exit_date", args):
        d = dict(r)
        d["sizing"] = _loads(d.pop("sizing_json"))
        d["odds_symbol"] = _loads(d.pop("odds_symbol_json"))
        d["odds_setup"] = _loads(d.pop("odds_setup_json"))
        d["odds_used"] = _loads(d.pop("odds_used_json"))
        out.append(d)
    return out


# ---- setup stats / dominance ----------------------------------------------------------------
def save_setup_stats(conn, market: str, setup: str, stats: dict[str, OddsResult]) -> None:
    now = _now()
    for bucket, res in stats.items():
        conn.execute("INSERT OR REPLACE INTO setup_stats VALUES (?,?,?,?,?)",
                     (market, setup, bucket, dumps(res), now))
    conn.commit()


def get_setup_stats(conn, market: str, setup: str, bucket: str) -> OddsResult | None:
    r = conn.execute("SELECT json FROM setup_stats WHERE market=? AND setup=? AND bucket=?",
                     (market, setup, bucket)).fetchone()
    return None if r is None else OddsResult(**json.loads(r["json"]))


def setup_stats_has_legacy(conn, market: str) -> bool:
    """Rows written before buckets were recorded need a recompute."""
    for r in conn.execute("SELECT json FROM setup_stats WHERE market=?", (market,)):
        if not json.loads(r["json"]).get("bucket"):
            return True
    return False


def setup_stats_counts(conn) -> dict:
    out: dict = {}
    for r in conn.execute("SELECT market, setup, bucket, json FROM setup_stats ORDER BY market, setup, bucket"):
        out.setdefault(r["market"], {}).setdefault(r["setup"], {})[r["bucket"]] = json.loads(r["json"])["n"]
    return out


def setup_stats_updated(conn, market: str) -> datetime | None:
    r = conn.execute("SELECT MIN(updated_at) u FROM setup_stats WHERE market=?", (market,)).fetchone()
    return datetime.fromisoformat(r["u"]) if r and r["u"] else None


def add_dominance(conn, as_of: date, value: float) -> None:
    conn.execute("INSERT OR REPLACE INTO dominance_history VALUES (?,?)", (as_of.isoformat(), value))
    conn.commit()


def dominance_history(conn) -> list[tuple[date, float]]:
    return [(date.fromisoformat(r["as_of"]), r["value"])
            for r in conn.execute("SELECT * FROM dominance_history ORDER BY as_of")]


# ---- settings -------------------------------------------------------------------------------
def default_settings() -> dict:
    acc = load_defaults()["account"]
    return {"capital": acc["capital"], "risk_pct": acc["risk_pct"], "watchlist_stocks": [],
            "watchlist_crypto": [], "setup_done": False}


OVERRIDES_KEY = "overrides"


def get_settings(conn) -> dict:
    s = default_settings()
    for r in conn.execute("SELECT key, json FROM settings WHERE key != ? AND key NOT LIKE 'meta.%'", (OVERRIDES_KEY,)):
        s[r["key"]] = json.loads(r["json"])
    return s


def get_overrides(conn) -> dict:
    r = conn.execute("SELECT json FROM settings WHERE key=?", (OVERRIDES_KEY,)).fetchone()
    return json.loads(r["json"]) if r else {}


def _save_overrides(conn, ov: dict) -> dict:
    conn.execute("INSERT OR REPLACE INTO settings VALUES (?,?)", (OVERRIDES_KEY, json.dumps(ov)))
    conn.commit()
    return ov


PER_MARKET_KEYS = ("plan.exit_mode", "scoring.weights.")  # became separate for crypto on 2026-12-04


def migrate_market_overrides(conn) -> None:
    """Once: Admin overrides of settings that later got a crypto-only value applied to both markets when they were
    saved, so copy them to the crypto key (the user's choice wins over the new crypto default)."""
    if get_meta(conn, "migrated.market_overrides"):
        return
    ov = get_overrides(conn)
    copy = {f"crypto_overrides.{k}": v for k, v in ov.items()
            if k.startswith(PER_MARKET_KEYS) and f"crypto_overrides.{k}" not in ov}
    if copy:
        put_overrides(conn, copy)
    set_meta(conn, "migrated.market_overrides", True)


SIGNAL_STRATEGIES = ("pullback", "high52", "momentum_burst")
TO_EACH_STRATEGY = {"plan.exit_mode": "plan.exit_mode", "crypto_overrides.plan.exit_mode": "crypto.plan.exit_mode",
                    "plan.trail_max_bars": "plan.trail_max_bars", "plan.chandelier_atr": "plan.chandelier_atr"}


def migrate_strategy_overrides(conn) -> None:
    """Once (2026-12-10, every strategy got its own settings): a setup switched on or off becomes its strategy's
    switch, and exit settings changed before then are copied to every signal strategy. Risk limits are not copied:
    they are now per strategy with smaller defaults. Switches of removed setups are dropped."""
    if get_meta(conn, "migrated.strategy_overrides"):
        return
    ov = get_overrides(conn)
    new = {k: v for k, v in ov.items() if not k.startswith("setups.enabled.") and k not in TO_EACH_STRATEGY}
    for k, v in ov.items():
        if k.startswith("setups.enabled.") and (sid := k.removeprefix("setups.enabled.")) in SIGNAL_STRATEGIES:
            new.setdefault(f"strategies.{sid}.enabled", v)
        if k in TO_EACH_STRATEGY:
            for sid in SIGNAL_STRATEGIES:
                new.setdefault(f"strategies.{sid}.{TO_EACH_STRATEGY[k]}", v)
    _save_overrides(conn, new)
    set_meta(conn, "migrated.strategy_overrides", True)


def migrate_earnings_overrides(conn) -> None:
    """Once (2026-12-10, earnings guard per strategy): the old general earnings veto window, or the veto switched off,
    becomes every signal strategy's own skip window."""
    if get_meta(conn, "migrated.earnings_overrides"):
        return
    ov = get_overrides(conn)
    days, on = ov.pop("news.earnings_veto_days", None), ov.pop("news.veto_enabled.earnings", None)
    if on is False:
        days = 0
    if days is not None:
        ov["earnings.skip_days"] = days
        for sid in SIGNAL_STRATEGIES:
            ov.setdefault(f"strategies.{sid}.earnings.skip_days", days)
    _save_overrides(conn, ov)
    set_meta(conn, "migrated.earnings_overrides", True)


def migrate_tax_overrides(conn) -> None:
    """Once (2026-12-23, G3): a single saved tax rate becomes both the stock and the crypto rate."""
    if get_meta(conn, "migrated.tax_overrides"):
        return
    ov = get_overrides(conn)
    if (old := ov.pop("account.tax_pct", None)) is not None:
        ov.setdefault("account.tax_pct_stocks", old)
        ov.setdefault("account.tax_pct_crypto", old)
    _save_overrides(conn, ov)
    set_meta(conn, "migrated.tax_overrides", True)


def migrate_core_book(conn) -> None:
    """Once (2026-12-23): the Core book takes over from the multi-asset trend: its on/off switch and capital share, and
    what the app holds for it at Alpaca paper (the next rebalance trades only the difference). A saved "Normal" risk
    profile (0.5% × 4 positions) becomes today's Normal (0.25% × 8): the same total risk."""
    if get_meta(conn, "migrated.core_book"):
        return
    old = "strategies.trend_portfolio."
    ov = get_overrides(conn)
    for k in ("enabled", "capital_pct"):
        if old + k in ov:
            ov.setdefault(f"strategies.core_book.{k}", ov[old + k])
    ov = {k: v for k, v in ov.items() if not k.startswith(old)}
    for s in ("pullback", "high52", "momentum_burst"):
        normal = {f"strategies.{s}.risk.per_trade_pct": 0.5, f"strategies.{s}.risk.max_positions": 4}
        if all(ov.get(k) == v for k, v in normal.items()):
            ov = {k: v for k, v in ov.items() if k not in normal}
    _save_overrides(conn, ov)
    if conn.execute("SELECT 1 FROM sqlite_master WHERE name = 'alpaca_portfolio'").fetchone():
        conn.execute("UPDATE alpaca_portfolio SET key = 'core_book' WHERE key = 'trend_portfolio'")
        conn.commit()
    set_meta(conn, "migrated.core_book", True)


def put_overrides(conn, flat: dict) -> dict:
    return _save_overrides(conn, {**get_overrides(conn), **flat})


def delete_overrides(conn, keys: list[str] | None) -> dict:
    if keys is None:
        return _save_overrides(conn, {})
    ov = get_overrides(conn)
    for k in keys:
        for kk in (k, f"{k}.hour", f"{k}.minute"):
            ov.pop(kk, None)
    return _save_overrides(conn, ov)


STALE_TS = "1970-01-01T00:00:00+00:00"


def upgrade(conn) -> None:
    """Settings saved by older versions of the app, brought to today's form. Does nothing the second time."""
    migrate_market_overrides(conn)
    migrate_strategy_overrides(conn)         # after it: crypto exit copies are moved per strategy too
    migrate_earnings_overrides(conn)
    migrate_tax_overrides(conn)
    migrate_core_book(conn)


def mark_setup_stats_stale(conn, market: str | None = None) -> None:
    """Keep the old stats usable but make the next run recompute them."""
    if market:
        conn.execute("UPDATE setup_stats SET updated_at=? WHERE market=?", (STALE_TS, market))
    else:
        conn.execute("UPDATE setup_stats SET updated_at=?", (STALE_TS,))
    conn.commit()


def drop_setup_stats_except(conn, market: str, keep: list[str]) -> None:
    qs = ",".join("?" for _ in keep) or "''"
    conn.execute(f"DELETE FROM setup_stats WHERE market=? AND setup NOT IN ({qs})", (market, *keep))
    conn.commit()


def put_settings(conn, patch: dict) -> dict:
    for k, v in patch.items():
        conn.execute("INSERT OR REPLACE INTO settings VALUES (?,?)", (k, json.dumps(v)))
    conn.commit()
    return get_settings(conn)


# ---- logs ------------------------------------------------------------------------------------
def query_logs(conn, level: str | None = None, market: str | None = None, run_id: int | None = None,
               q: str | None = None, before_id: int | None = None, limit: int = 200) -> list[dict]:
    where, args = [], []
    if level:
        allowed = [k for k, v in LEVELS.items() if v >= LEVELS.get(level.upper(), 0)]
        where.append(f"level IN ({','.join('?' for _ in allowed)})")
        args += allowed
    if market:
        where.append("market=?")
        args.append(market)
    if run_id is not None:
        where.append("run_id=?")
        args.append(run_id)
    if q:
        where.append("(LOWER(message) LIKE ? OR LOWER(logger) LIKE ?)")
        args += [f"%{q.lower()}%"] * 2
    if before_id is not None:
        where.append("id < ?")
        args.append(before_id)
    sql = "SELECT * FROM logs" + (" WHERE " + " AND ".join(where) if where else "") + " ORDER BY id DESC LIMIT ?"
    return [dict(r) for r in conn.execute(sql, [*args, limit])]


def prune_logs(conn, days: int = 30) -> int:
    from datetime import timedelta

    cutoff = (datetime.now(UTC) - timedelta(days=days)).isoformat()
    cur = conn.execute("DELETE FROM logs WHERE ts < ?", (cutoff,))
    conn.commit()
    return cur.rowcount


# ---- sentiment history ----------------------------------------------------------------------
def add_sentiment_snapshot(conn, market: str, symbol: str, day: date, rate: float) -> None:
    conn.execute("INSERT OR REPLACE INTO sentiment_history VALUES (?,?,?,?)",
                 (market, symbol, day.isoformat(), rate))
    conn.commit()


def sentiment_baseline(conn, market: str, symbol: str, before: date) -> tuple[float | None, int]:
    rows = [r[0] for r in conn.execute(
        "SELECT msgs_per_hour FROM sentiment_history WHERE market=? AND symbol=? AND day < ? "
        "ORDER BY day DESC LIMIT 30", (market, symbol, before.isoformat()))]
    if not rows:
        return None, 0
    rows.sort()
    n = len(rows)
    median = rows[n // 2] if n % 2 else (rows[n // 2 - 1] + rows[n // 2]) / 2
    return float(median), n


# ---- catalyst calendar ----------------------------------------------------------------------
def add_event(conn, market: str, symbol: str, day: date, kind: str, note: str, block: bool) -> int:
    cur = conn.execute("INSERT INTO events(market, symbol, day, kind, note, block, created_at) VALUES(?,?,?,?,?,?,?)",
                       (market, symbol, day.isoformat(), kind, note, int(block), _now()))
    conn.commit()
    return cur.lastrowid


def list_events(conn, symbol: str | None = None, market: str | None = None, start: date | None = None,
                end: date | None = None) -> list[dict]:
    q, args = "SELECT * FROM events WHERE 1=1", []
    for cond, val in (("symbol = ?", symbol), ("market = ?", market),
                      ("day >= ?", start.isoformat() if start else None), ("day <= ?", end.isoformat() if end else None)):
        if val is not None:
            q += f" AND {cond}"
            args.append(val)
    rows = conn.execute(q + " ORDER BY day, id", args).fetchall()
    return [{**dict(r), "block": bool(r["block"])} for r in rows]


def delete_event(conn, event_id: int) -> bool:
    n = conn.execute("DELETE FROM events WHERE id = ?", (event_id,)).rowcount
    conn.commit()
    return n > 0


# ---- data quality ---------------------------------------------------------------------------
def save_data_issues(conn, run_id: int, market: str, rows: list[dict]) -> None:
    conn.executemany('INSERT INTO data_issues(run_id, market, symbol, "check", severity, detail, first_date) '
                     "VALUES(?,?,?,?,?,?,?)",
                     [(run_id, market, r["symbol"], r["check"], r["severity"], r.get("detail"), r.get("first_date"))
                      for r in rows])
    conn.execute("DELETE FROM data_issues WHERE market = ? AND run_id NOT IN "
                 "(SELECT DISTINCT run_id FROM data_issues WHERE market = ? ORDER BY run_id DESC LIMIT 10)",
                 (market, market))
    conn.commit()


def latest_data_issues(conn, market: str) -> list[dict]:
    row = conn.execute("SELECT MAX(run_id) FROM data_issues WHERE market = ?", (market,)).fetchone()
    if row[0] is None:
        return []
    rows = conn.execute('SELECT run_id, symbol, "check", severity, detail, first_date FROM data_issues '
                        "WHERE market = ? AND run_id = ? ORDER BY severity, symbol", (market, row[0])).fetchall()
    return [dict(r) for r in rows]


# ---- validation (out-of-sample / calibration) ------------------------------------------------
def save_validation(conn, market: str, setup: str, data: dict) -> None:
    conn.execute("INSERT OR REPLACE INTO validation(market, setup, json, updated_at) VALUES(?,?,?,?)",
                 (market, setup, dumps(data), _now()))
    conn.commit()


def get_validation(conn, market: str) -> dict[str, dict]:
    rows = conn.execute("SELECT setup, json, updated_at FROM validation WHERE market = ?", (market,)).fetchall()
    return {r["setup"]: {**_loads(r["json"]), "updated_at": r["updated_at"]} for r in rows}


def data_quality_report(conn, market: str) -> dict:
    """Issues of the latest finished run of the market (empty when that run was clean)."""
    row = conn.execute("SELECT MAX(id) FROM runs WHERE market = ? AND finished_at IS NOT NULL", (market,)).fetchone()
    run_id = row[0]
    if run_id is None:
        return {"run_id": None, "issues": []}
    rows = conn.execute('SELECT run_id, symbol, "check", severity, detail, first_date FROM data_issues '
                        "WHERE market = ? AND run_id = ? ORDER BY severity, symbol", (market, run_id)).fetchall()
    return {"run_id": run_id, "issues": [dict(r) for r in rows]}


# ---- positions ------------------------------------------------------------------------------
def add_position(conn, signal: dict, entry: float, qty: float, opened_at: date, sector: str | None,
                 note: str = "") -> int:
    cur = conn.execute(
        "INSERT INTO positions(signal_id, market, symbol, setup, sector, opened_at, entry, qty, initial_stop, stop, "
        "target, status, note, created_at, direction, exit_mode, paid_price, paid_qty) VALUES (?,?,?,?,?,?,?,?,?,?,?, 'open', ?, ?, ?, ?, ?, ?)",
        (signal["id"], signal["market"], signal["symbol"], signal["setup"], sector, opened_at.isoformat(), entry, qty,
         signal["stop"], signal["stop"], signal.get("target_2r"), note, _now(), signal.get("direction") or "long",
         signal.get("exit_mode") or "fixed", entry, qty))
    conn.commit()
    return int(cur.lastrowid)


def _alerts_for(conn, pid: int, include_dismissed: bool = False) -> list[dict]:
    q = "SELECT * FROM position_alerts WHERE position_id = ?" + ("" if include_dismissed else " AND dismissed = 0")
    rows = conn.execute(q + " ORDER BY CASE level WHEN 'sell' THEN 0 ELSE 1 END, id", (pid,)).fetchall()
    return [{**dict(r), "dismissed": bool(r["dismissed"])} for r in rows]


def get_position(conn, pid: int) -> dict | None:
    r = conn.execute("SELECT * FROM positions WHERE id = ?", (pid,)).fetchone()
    return {**dict(r), "alerts": _alerts_for(conn, pid)} if r else None


def list_positions(conn, status: str | None = None) -> list[dict]:
    q, args = "SELECT * FROM positions", []
    if status:
        q += " WHERE status = ?"
        args.append(status)
    rows = conn.execute(q + " ORDER BY opened_at DESC, id DESC", args).fetchall()
    return [{**dict(r), "alerts": _alerts_for(conn, r["id"])} for r in rows]


def open_position_for(conn, market: str, symbol: str) -> dict | None:
    r = conn.execute("SELECT id FROM positions WHERE market = ? AND symbol = ? AND status = 'open'",
                     (market, symbol)).fetchone()
    return get_position(conn, r["id"]) if r else None


def update_position_stop(conn, pid: int, stop: float, changed_on: date | None = None) -> None:
    """A moved stop is only checked against bars after the change (older bars knew the old stop)."""
    conn.execute("UPDATE positions SET stop = ?, stop_changed_at = ? WHERE id = ?",
                 (stop, (changed_on or date.today()).isoformat(), pid))
    conn.commit()


def close_position(conn, pid: int, exit_price: float, closed_at: date) -> None:
    conn.execute("UPDATE positions SET status = 'closed', exit_price = ?, closed_at = ? WHERE id = ?",
                 (exit_price, closed_at.isoformat(), pid))
    conn.commit()


def add_alert(conn, position_id: int, alert: dict) -> bool:
    """Store an alert once per (position, kind, key); False when it already exists (dismissed or not)."""
    cur = conn.execute("INSERT OR IGNORE INTO position_alerts(position_id, kind, key, level, text, created_at) "
                       "VALUES (?,?,?,?,?,?)",
                       (position_id, alert["kind"], alert["key"], alert["level"], alert["text"], _now()))
    conn.commit()
    return cur.rowcount == 1


def dismiss_alert(conn, position_id: int, alert_id: int) -> bool:
    n = conn.execute("UPDATE position_alerts SET dismissed = 1 WHERE id = ? AND position_id = ?",
                     (alert_id, position_id)).rowcount
    conn.commit()
    return n > 0


def rescale_open_positions(conn, market: str, symbol: str, factor: float) -> int:
    """After a split, move open positions to the new price scale (prices × factor, qty ÷ factor). A dividend only lowers
    the entry (the payout is profit) and the first stop with it: your shares, stop and target stay what they are."""
    from app.store import is_split

    if not is_split(factor):
        n = conn.execute("UPDATE positions SET entry=entry*?, initial_stop=initial_stop*? WHERE market=? AND symbol=? AND status='open'",
                         (factor, factor, market, symbol)).rowcount
        conn.commit()
        return n
    n = conn.execute("UPDATE positions SET entry=entry*?, stop=stop*?, initial_stop=initial_stop*?, "
                     "target=target*?, qty=qty/? WHERE market=? AND symbol=? AND status='open'",
                     (factor, factor, factor, factor, factor, market, symbol)).rowcount
    conn.commit()
    return n


def delete_position(conn, pid: int) -> bool:
    conn.execute("DELETE FROM position_alerts WHERE position_id = ?", (pid,))
    n = conn.execute("DELETE FROM positions WHERE id = ?", (pid,)).rowcount
    conn.commit()
    return n > 0


def tracked_trades(conn, market: str | None = None, setup: str | None = None) -> list[dict]:
    """Every signal the app tracks automatically (Confirmed/Watch, vetoed excluded) with its outcome, newest first."""
    sql = ("SELECT s.id, s.market, s.symbol, s.setup, s.signal_date, s.status, s.action, s.score, s.entry_type, "
           "COALESCE(s.direction, 'long') direction, COALESCE(s.exit_mode, 'fixed') exit_mode, "
           "s.entry, s.stop, s.target_2r, o.state, o.entry_date, o.entry_price, o.exit_date, o.exit_price, o.r, "
           "o.bars_held FROM outcomes o JOIN signals s ON s.id = o.signal_id WHERE s.vetoed = 0")
    args: list = []
    for col, val in (("s.market", market), ("s.setup", setup)):
        if val:
            sql += f" AND {col} = ?"
            args.append(val)
    rows = conn.execute(sql + " ORDER BY s.signal_date DESC, s.id DESC", args).fetchall()
    derived = {"confirmed": "buy", "watch": "wait", "no_buy": "skip"}
    return [{**dict(r), "action": r["action"] or derived.get(r["status"], "skip")} for r in rows]


def get_meta(conn, key: str):
    r = conn.execute("SELECT json FROM settings WHERE key = ?", (f"meta.{key}",)).fetchone()
    return _loads(r["json"]) if r else None


def set_meta(conn, key: str, value) -> None:
    conn.execute("INSERT OR REPLACE INTO settings(key, json) VALUES(?, ?)", (f"meta.{key}", dumps(value)))
    conn.commit()


def put_names(conn, market: str, names: dict[str, str]) -> None:
    """Full company / coin names, shown next to tickers."""
    now = _now()
    conn.executemany("INSERT OR REPLACE INTO names(market, symbol, name, updated_at) VALUES (?,?,?,?)",
                     [(market, s, n, now) for s, n in names.items() if n])
    conn.commit()


def get_names(conn, market: str, symbols: list[str]) -> dict[str, str]:
    if not symbols:
        return {}
    marks = ",".join("?" * len(symbols))
    rows = conn.execute(f"SELECT symbol, name FROM names WHERE market=? AND symbol IN ({marks})",  # noqa: S608
                        [market, *symbols]).fetchall()
    return {r["symbol"]: r["name"] for r in rows}


# ---- live tracking of the portfolio strategies (never rewritten) ---------------------------------------------
def add_portfolio_decision(conn, key: str, period_end: str, decided_on: str, weights: dict, settings: dict) -> bool:
    """Saves a rebalance decision the first time it is made; an existing one is never changed. True when added."""
    cur = conn.execute("INSERT OR IGNORE INTO portfolio_decisions(key, period_end, decided_on, weights_json, settings_json, "
                       "created_at) VALUES (?,?,?,?,?,?)",
                       (key, period_end, decided_on, json.dumps(weights), json.dumps(settings), _now()))
    conn.commit()
    return cur.rowcount > 0


def portfolio_decisions(conn, key: str) -> list[dict]:
    return [{"key": r["key"], "period_end": r["period_end"], "decided_on": r["decided_on"],
             "weights": json.loads(r["weights_json"]), "settings": json.loads(r["settings_json"])}
            for r in conn.execute("SELECT * FROM portfolio_decisions WHERE key=? ORDER BY decided_on, period_end", (key,))]
