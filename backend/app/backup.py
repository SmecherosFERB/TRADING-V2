"""Backups of what can't be downloaded again: your trades, settings, signals, the live trial and the Crypto Pro bots.

One zip a day in `backups/` of the data folder. The files hold no secrets (Alpaca, Reddit, the password), so they can be downloaded;
a restore keeps the secrets stored now. Prices aren't included: the next run downloads them again.
"""
from __future__ import annotations

import io
import logging
import os
import re
import sqlite3
import tempfile
import zipfile
from contextlib import closing, contextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path

from app import db
from app.settings_schema import SCHEMA

log = logging.getLogger(__name__)
MAIN, PRO = "trading.db", "crypto_pro.db"
MUST_HAVE = {MAIN: {"settings", "signals", "positions", "journal"}, PRO: {"bots", "bot_state"}}
SECRETS = [f.key for f in SCHEMA if f.secret]
NAME = re.compile(r"backup-(\d{4}-\d{2}-\d{2}T\d{6}Z)-(daily|manual|before-restore)\.zip")
STAMP = "%Y-%m-%dT%H%M%SZ"
DAYS, MONTHS, OTHERS = 14, 12, 5          # kept: that many daily ones, one per month, and the newest of the other kinds
EVERY = timedelta(hours=23)
MAX_UPLOAD, MAX_DB = 200 * 2**20, 2 * 2**30


class NotABackup(Exception):
    """The file isn't a backup of this app, or it is damaged."""


@contextmanager
def explained(path: Path):
    """Around opening a database at startup: a damaged one can only be put back by hand, so say how."""
    try:
        yield
    except sqlite3.OperationalError:                # locked, no space, no permission: says so itself
        raise
    except sqlite3.DatabaseError as e:
        raise RuntimeError(f"{path} is damaged ({e}). The daily backups in {path.parent / 'backups'} are not touched: "
                           'README, "If the database is damaged", has the three steps to put the last one back.') from e


def name_of(at: datetime, kind: str) -> str:
    return f"backup-{at.astimezone(UTC):{STAMP}}-{kind}.zip"


def listed(data: Path) -> list[dict]:
    """Newest first."""
    out = []
    for p in (data / "backups").glob("*.zip"):
        if m := NAME.fullmatch(p.name):
            at = datetime.strptime(m[1], STAMP).replace(tzinfo=UTC)
            out.append({"name": p.name, "at": at.isoformat(), "kind": m[2], "bytes": p.stat().st_size})
    return sorted(out, key=lambda b: b["name"], reverse=True)


def path_of(data: Path, name: str) -> Path:
    p = data / "backups" / name
    if not NAME.fullmatch(name) or not p.is_file():
        raise FileNotFoundError(name)
    return p


def _copy(source: Path, target: Path) -> None:
    """A consistent copy, also while the app writes."""
    with closing(sqlite3.connect(source, timeout=30)) as a, closing(sqlite3.connect(target)) as b:
        a.backup(b)
        b.execute("PRAGMA journal_mode=DELETE")


def _without_secrets(copy: Path) -> None:
    with closing(sqlite3.connect(copy)) as c:
        c.row_factory = sqlite3.Row
        if (ov := db.get_overrides(c)).keys() & set(SECRETS):
            db.delete_overrides(c, [k for k in SECRETS if k in ov])
        db.set_meta(c, "access", None)      # the password and its key
        c.execute("VACUUM")                 # otherwise the old text stays readable in the file's free pages


def _sound(copy: Path) -> bool:
    try:
        with closing(sqlite3.connect(copy)) as c:
            return c.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
    except sqlite3.DatabaseError:
        return False


def make(data: Path, now: datetime, kind: str = "manual") -> Path:
    folder = data / "backups"
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / name_of(now, kind)
    with tempfile.TemporaryDirectory(dir=folder, prefix="making-") as tmp:
        part = Path(tmp) / "part.zip"
        with zipfile.ZipFile(part, "w", zipfile.ZIP_DEFLATED) as z:
            for name in (MAIN, PRO):
                if (data / name).exists():
                    copy = Path(tmp) / name
                    _copy(data / name, copy)
                    if kind != "before-restore" and not _sound(copy):       # it must not push out the good ones
                        raise sqlite3.DatabaseError(f"{name} is damaged: not backed up; the earlier backups are kept")
                    if name == MAIN:
                        _without_secrets(copy)
                    z.write(copy, name)
        os.replace(part, target)            # a backup is either complete or not there
    log.info("backup saved: %s (%.1f MB)", target.name, target.stat().st_size / 2**20)
    prune(data)
    return target


def daily(data: Path, now: datetime) -> Path | None:
    last = next((b for b in listed(data) if b["kind"] == "daily"), None)
    if last and now - datetime.fromisoformat(last["at"]) < EVERY:
        return None
    return make(data, now, "daily")


def prune(data: Path) -> None:
    keep, months = set(), {}
    every = listed(data)
    days = [b["name"] for b in every if b["kind"] == "daily"]
    keep |= set(days[:DAYS])
    for n in days:
        months.setdefault(n[7:14], n)       # the newest of each month
    keep |= set(list(months.values())[:MONTHS])
    for kind in ("manual", "before-restore"):
        keep |= set([b["name"] for b in every if b["kind"] == kind][:OTHERS])
    for b in every:
        if b["name"] not in keep:
            (data / "backups" / b["name"]).unlink(missing_ok=True)


def _triggers(c: sqlite3.Connection) -> set[tuple]:
    return {tuple(r) for r in c.execute("SELECT type, name, sql FROM sqlite_master WHERE type IN ('trigger', 'view')")}


def _check(name: str, path: Path) -> None:
    with closing(sqlite3.connect(":memory:")) as fresh:
        if name == MAIN:
            fresh.executescript(db.SCHEMA)
        ours = _triggers(fresh)
    try:
        with closing(sqlite3.connect(path)) as c:
            if c.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                raise NotABackup(f"{name} in this file is damaged")
            tables = {r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
            if not MUST_HAVE[name] <= tables or not _triggers(c) <= ours:
                raise NotABackup(f"{name} in this file is not from TRADING-V2")
    except sqlite3.DatabaseError as e:
        raise NotABackup(f"{name} in this file can't be read") from e


def _unpack(content: bytes, folder: Path) -> list[str]:
    try:
        with zipfile.ZipFile(io.BytesIO(content)) as z:
            names = z.namelist()
            if MAIN not in names or not set(names) <= {MAIN, PRO} or len(names) != len(set(names)):
                raise NotABackup("This is not a backup of TRADING-V2")
            if any(i.file_size > MAX_DB for i in z.infolist()):
                raise NotABackup("The databases in this file are too large")
            for n in names:
                (folder / n).write_bytes(z.read(n))
    except (zipfile.BadZipFile, EOFError, NotImplementedError, RuntimeError, OSError) as e:
        raise NotABackup("This is not a backup of TRADING-V2, or the file is damaged") from e
    return names


def _newer_versions(copy: Path, live: Path) -> None:
    """An open Crypto Pro page (or the brain) takes over a state only when its version is higher than the one it has."""
    if not live.exists():
        return
    with closing(sqlite3.connect(live, timeout=30)) as c:
        top = c.execute("SELECT COALESCE(MAX(version), 0) FROM bot_state").fetchone()[0]
    with closing(sqlite3.connect(copy)) as c:
        c.execute("UPDATE bot_state SET version = version + ?, source = 'restore'", (top,))
        c.commit()


def restore(data: Path, content: bytes, now: datetime) -> Path:
    """Put a backup back. The state before it is saved first, and returned, so a restore can be undone."""
    with tempfile.TemporaryDirectory(dir=data, prefix="restoring-") as tmp:
        folder = Path(tmp)
        names = _unpack(content, folder)
        for n in names:
            _check(n, folder / n)
        undo = make(data, now, "before-restore")
        with closing(db.connect(data / MAIN)) as c:
            secrets = {k: v for k, v in db.get_overrides(c).items() if k in SECRETS}
            access = db.get_meta(c, "access")
        with closing(db.connect(folder / MAIN)) as c:
            db.upgrade(c)                    # a backup from an older version of the app
            db.close_interrupted_runs(c)     # saved in the middle of a run
            db.delete_overrides(c, SECRETS)
            db.put_overrides(c, secrets)
            db.set_meta(c, "access", access)
        if PRO in names:
            _newer_versions(folder / PRO, data / PRO)
        for n in names:
            with closing(sqlite3.connect(folder / n)) as a, closing(sqlite3.connect(data / n, timeout=30)) as b:
                a.backup(b)
    log.warning("backup restored; the state before it is in %s", undo.name)
    return undo
