"""Crypto Pro API (/api/pro): its own database file, nothing shared with the main app's endpoints. Every bot has its
own paths under /api/pro/bots/{bot}/..."""
from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Body, Header, HTTPException, Query
from pydantic import BaseModel, Field

from app.backup import explained
from app.config import get_param
from app.pro.gold import GoldFeed, make_gold_router
from app.pro.presets import PRESETS, public_presets
from app.pro.store import KEYS, ProStore, UnknownBot
from app.pro.yardstick import next_to_holding
from app.store import BarStore


class NewBot(BaseModel):
    name: str = Field(min_length=1, max_length=60)
    preset: str = "default"
    copy_from: str | None = None


class BotPatch(BaseModel):
    name: str | None = Field(default=None, max_length=60)
    enabled: bool | None = None


def make_pro_router(db_path: Path, extra: list[APIRouter] | None = None, bars: BarStore | None = None) -> APIRouter:
    with explained(db_path):
        store = ProStore(db_path)
    r = APIRouter(prefix="/api/pro", tags=["crypto-pro"])

    def bot_or_404(bot: str) -> dict:
        try:
            return store.get_bot(bot)
        except UnknownBot:
            raise HTTPException(404, "Unknown bot") from None

    @r.get("/enabled")
    def enabled():  # the main app's Admin switch (read-only here); the pages and the brain stop trading when off
        return {"enabled": bool(get_param("crypto_pro.enabled"))}

    @r.get("/presets")
    def presets():
        return public_presets()

    @r.get("/test")
    def test():
        """The default rules replayed on three years of real minutes (scripts/crypto_pro_lab.py)."""
        return json.loads((Path(__file__).resolve().parent.parent / "research" / "crypto_pro_test.json").read_text())

    # ---- bots -------------------------------------------------------------------------------------------
    @r.get("/bots")
    def bots():
        rows = store.bot_summaries()
        if bars is None:
            return rows
        today = datetime.now(UTC).date()
        return [b | next_to_holding(b, store.get_state(b["id"]), bars, today) for b in rows]

    @r.post("/bots", status_code=201)
    def create_bot(body: NewBot):
        if body.preset not in PRESETS:
            raise HTTPException(422, "Unknown preset")
        if body.copy_from:
            bot_or_404(body.copy_from)
        return store.create_bot(body.name, body.preset, body.copy_from)

    @r.get("/bots/{bot}")
    def get_bot(bot: str):
        return bot_or_404(bot)

    @r.patch("/bots/{bot}")
    def patch_bot(bot: str, body: BotPatch):
        bot_or_404(bot)
        return store.update_bot(bot, body.name, body.enabled)

    @r.delete("/bots/{bot}")
    def delete_bot(bot: str):
        bot_or_404(bot)
        store.delete_bot(bot)
        return {"deleted": bot}

    # ---- one bot's data ---------------------------------------------------------------------------------
    @r.get("/bots/{bot}/state")
    def get_state(bot: str):
        bot_or_404(bot)
        return store.get_state(bot)

    @r.put("/bots/{bot}/state/{key}")
    def put_state(bot: str, key: str, value: Any = Body(...), x_pro_source: str = Header("browser")):
        bot_or_404(bot)
        if key not in KEYS:
            raise HTTPException(404, "Unknown key")
        return {"saved": key, "version": store.save_state(bot, key, value, x_pro_source)}

    @r.get("/bots/{bot}/versions")
    def versions(bot: str):
        bot_or_404(bot)
        return store.versions(bot)

    @r.post("/bots/{bot}/heartbeat")
    def heartbeat(bot: str, info: dict = Body(default_factory=dict)):
        bot_or_404(bot)
        store.heartbeat(bot, info)
        return {"ok": True}

    @r.get("/bots/{bot}/brain")
    def brain(bot: str):
        bot_or_404(bot)
        return store.brain_status(bot)

    @r.get("/bots/{bot}/trades")
    def trades(bot: str, limit: int = Query(500, ge=1, le=5000), offset: int = Query(0, ge=0), partial: bool = False):
        bot_or_404(bot)
        return {"trades": store.list_trades(bot, limit, offset, partial), "stats": store.stats(bot)}

    @r.get("/bots/{bot}/signals")
    def signals(bot: str, limit: int = Query(500, ge=1, le=5000)):
        bot_or_404(bot)
        return store.list_signals(bot, limit)

    @r.get("/bots/{bot}/stats")
    def stats(bot: str):
        bot_or_404(bot)
        return store.stats(bot)

    @r.get("/bots/{bot}/breakdown")
    def breakdown(bot: str):
        bot_or_404(bot)
        return store.breakdown(bot)

    r.include_router(make_gold_router(GoldFeed(db_path)))  # XAU/USD spot for gold bots
    for sub in extra or []:
        r.include_router(sub)
    return r
