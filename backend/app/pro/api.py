"""Crypto Pro API (/api/pro): its own database file, nothing shared with the main app's endpoints."""
from __future__ import annotations

from pathlib import Path
from typing import Any

from fastapi import APIRouter, Body, HTTPException, Query

from app.pro.store import KEYS, ProStore


def make_pro_router(db_path: Path) -> APIRouter:
    store = ProStore(db_path)
    r = APIRouter(prefix="/api/pro", tags=["crypto-pro"])

    @r.get("/state")
    def get_state():
        return store.get_state()

    @r.put("/state/{key}")
    def put_state(key: str, value: Any = Body(...)):
        if key not in KEYS:
            raise HTTPException(404, "Unknown key")
        store.save_state(key, value)
        return {"saved": key}

    @r.get("/trades")
    def trades(limit: int = Query(500, ge=1, le=5000), offset: int = Query(0, ge=0), partial: bool = False):
        return {"trades": store.list_trades(limit, offset, partial), "stats": store.stats()}

    @r.get("/signals")
    def signals(limit: int = Query(500, ge=1, le=5000)):
        return store.list_signals(limit)

    @r.get("/stats")
    def stats():
        return store.stats()

    return r
