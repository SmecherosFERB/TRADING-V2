"""/api/admin: logs, advanced settings, system info."""
from __future__ import annotations

import os
import sqlite3
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path

from fastapi import APIRouter, Body, HTTPException, Query, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse, PlainTextResponse

from app import backup, db
from app.config import set_overrides
from app.models import MARKETS
from app.scheduler import Runner, reschedule
from app.settings_schema import changes_stats, current, validate
from app.store import BarStore


def _dir_size(p: Path) -> int:
    return sum(f.stat().st_size for f in p.rglob("*") if f.is_file()) if p.exists() else 0


def make_admin_router(db_path: Path, store: BarStore, runner: Runner,
                      get_scheduler: Callable[[], object | None]) -> APIRouter:
    r = APIRouter(prefix="/api/admin")

    def conn():
        return db.connect(db_path)

    def apply(c, changed: list[str]) -> list[dict]:
        ov = db.get_overrides(c)
        set_overrides(ov)
        if any(k.startswith("schedule.") for k in changed) and get_scheduler() is not None:
            reschedule(get_scheduler())
        if any(changes_stats(k) for k in changed):
            db.mark_setup_stats_stale(c)
        return current(ov)

    @r.get("/logs")
    def logs(level: str | None = None, market: str | None = None, run_id: int | None = None,
             q: str | None = None, before_id: int | None = None, limit: int = Query(200, ge=1, le=1000)):
        c = conn()
        try:
            return db.query_logs(c, level, market, run_id, q, before_id, limit)
        finally:
            c.close()

    @r.get("/logs/export", response_class=PlainTextResponse)
    def export(level: str | None = None, market: str | None = None, run_id: int | None = None,
               q: str | None = None):
        c = conn()
        try:
            rows = db.query_logs(c, level, market, run_id, q, None, 100_000)
        finally:
            c.close()
        lines = []
        for row in reversed(rows):
            tag = f" [{row['market']}#{row['run_id']}]" if row["market"] else ""
            lines.append(f"{row['ts']} {row['level']:<8} {row['logger']}{tag} {row['message']}")
            if row["traceback"]:
                lines += ["    " + ln for ln in row["traceback"].rstrip().splitlines()]
        return PlainTextResponse("\n".join(lines) + "\n",
                                 headers={"Content-Disposition": 'attachment; filename="trading-v2-logs.txt"'})

    @r.get("/settings")
    def get_settings():
        c = conn()
        try:
            return current(db.get_overrides(c))
        finally:
            c.close()

    @r.put("/settings")
    def put_settings(patch: dict = Body(...)):
        c = conn()
        try:
            cleaned, errors = validate(patch, db.get_overrides(c))
            if errors:
                raise HTTPException(422, {"errors": errors})
            db.put_overrides(c, cleaned)
            return apply(c, list(cleaned))
        finally:
            c.close()

    @r.delete("/settings/{key}")
    def reset_one(key: str):
        c = conn()
        try:
            db.delete_overrides(c, [key])
            return apply(c, [key])
        finally:
            c.close()

    @r.delete("/settings")
    def reset_all(keep_strategies: bool = False):
        """All settings back to their defaults — or, with keep_strategies, only the general ones."""
        c = conn()
        try:
            changed = [k for k in db.get_overrides(c) if not (keep_strategies and k.startswith("strategies."))]
            db.delete_overrides(c, changed if keep_strategies else None)
            return apply(c, changed)
        finally:
            c.close()

    @r.get("/data-quality")
    def data_quality(market: str = "stocks"):
        c = conn()
        try:
            return db.data_quality_report(c, market)
        finally:
            c.close()

    @r.get("/system")
    def system():
        c = conn()
        try:
            stats = {m: (u.isoformat() if (u := db.setup_stats_updated(c, m)) else None) for m in MARKETS}
            counts = db.setup_stats_counts(c)
        finally:
            c.close()
        sched = get_scheduler()
        next_runs = {}
        for job_id in ("stocks", "crypto", "catch_up"):
            job = sched.get_job(job_id) if sched is not None else None
            nrt = getattr(job, "next_run_time", None) if job else None
            next_runs[job_id] = nrt.isoformat() if nrt else None
        return {
            "version": os.environ.get("TV2_VERSION", "dev"),
            "data_dir_bytes": _dir_size(db_path.parent),
            "db_bytes": db_path.stat().st_size if db_path.exists() else 0,
            "cached_symbols": {m: len(list((store.root / m).glob("*.parquet"))) for m in MARKETS},
            "setup_stats_updated": stats,
            "setup_stats_counts": counts,
            "next_runs": next_runs,
            "running": runner.running(),
        }

    @r.get("/backups")
    def backups():
        return {"backups": backup.listed(db_path.parent)}

    @r.post("/backups")
    def make_backup():
        try:
            return {"name": backup.make(db_path.parent, datetime.now(UTC)).name}
        except (sqlite3.DatabaseError, OSError) as e:
            raise HTTPException(500, str(e)) from e

    @r.get("/backups/{name}")
    def download_backup(name: str):
        try:
            return FileResponse(backup.path_of(db_path.parent, name), media_type="application/zip", filename=name)
        except FileNotFoundError:
            raise HTTPException(404, "No such backup") from None

    @r.post("/backups/restore")
    async def restore_backup(request: Request):
        # only this app's own page can send this type: a form on another site can't
        if request.headers.get("content-type") != "application/zip":
            raise HTTPException(415, "Send the backup as application/zip")
        if any(runner.running().values()):
            raise HTTPException(409, "A run is in progress. Restore when it has finished.")
        content = bytearray()
        async for part in request.stream():
            content += part
            if len(content) > backup.MAX_UPLOAD:
                raise HTTPException(413, "This file is too large to be a backup")

        def work() -> str:
            undo = backup.restore(db_path.parent, bytes(content), datetime.now(UTC))
            c = conn()
            try:
                set_overrides(db.get_overrides(c))
            finally:
                c.close()
            if get_scheduler() is not None:
                reschedule(get_scheduler())
            return undo.name

        try:
            return {"undo": await run_in_threadpool(work)}
        except backup.NotABackup as e:
            raise HTTPException(422, str(e)) from None

    @r.post("/setup-stats/recompute", status_code=202)
    def recompute(market: str):
        if market not in MARKETS:
            raise HTTPException(422, "Unknown market")
        if runner.running().get(market):
            raise HTTPException(409, "A run for this market is already in progress")
        c = conn()
        try:
            db.mark_setup_stats_stale(c, market)
        finally:
            c.close()
        if not runner.start(market):
            raise HTTPException(409, "A run for this market is already in progress")
        return {"started": True}

    return r
