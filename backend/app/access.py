"""The optional password (Admin → Connections). Off by default: the app is made for a home network.

With a password, every page and every /api address needs a login, kept in a signed cookie for 90 days. The Crypto Pro brain
gets in with its own key, a file in `data/brain/` that only its container reads; the key opens Crypto Pro and nothing else.
Forgotten: `docker compose exec trading python -m app.access remove`, then restart.
"""
from __future__ import annotations

import hashlib
import hmac
import html
import os
import re
import secrets
import sys
import time
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import parse_qs, quote, urlsplit

from fastapi import APIRouter, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from pydantic import BaseModel, Field
from starlette.datastructures import Headers
from starlette.requests import HTTPConnection

from app import db

COOKIE, META = "tv2", "access"
DAYS, SHORTEST = 90, 8
TRIES, WAIT = 5, 300                      # wrong passwords from one address, and seconds until it may try again
OPEN = re.compile(r"/api/health|/api/access/login|/assets/[^/]+|/(favicon\.svg|icon-\d+\.png|icons\.svg|manifest\.webmanifest)")
BRAIN = re.compile(r"/api/pro/[\w/.-]+|/crypto-pro/[\w/.-]*|/api/regime")
_clock = time.monotonic


def _scrypt(password: str, salt: str) -> str:
    return hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=2**14, r=8, p=1).hex()


class Access:
    def __init__(self, db_path: Path):
        self.db_path = db_path
        self.token_file = db_path.parent / "brain" / "token"
        self.wrong: dict[str, list[float]] = {}
        self.load()

    def load(self) -> None:
        conn = db.connect(self.db_path)
        try:
            self.saved = db.get_meta(conn, META)
        finally:
            conn.close()
        if self.saved:
            self.token_file.parent.mkdir(parents=True, exist_ok=True)
            self.token_file.write_text(self._brain())
        else:
            self.token_file.unlink(missing_ok=True)

    def _sign(self, text: str) -> str:
        return hmac.new(bytes.fromhex(self.saved["key"]), text.encode(), hashlib.sha256).hexdigest()

    def _brain(self) -> str:
        return f"brain.{self._sign('brain')}"

    def is_right(self, password: str) -> bool:
        return hmac.compare_digest(_scrypt(password, self.saved["salt"]), self.saved["hash"])

    def set(self, password: str) -> None:
        """A new key too, so every other login ends."""
        salt = secrets.token_hex(16)
        conn = db.connect(self.db_path)
        try:
            db.set_meta(conn, META, {"salt": salt, "hash": _scrypt(password, salt), "key": secrets.token_hex(32)} if password else None)
        finally:
            conn.close()
        self.load()

    def cookie(self) -> str:
        end = str(int(time.time()) + DAYS * 86400)
        return f"{end}.{self._sign(end)}"

    def allows(self, cookie: str, path: str) -> bool:
        if self.saved is None or OPEN.fullmatch(path):
            return True
        end, _, mark = cookie.partition(".")
        if not hmac.compare_digest(mark.encode(), self._sign(end).encode()):
            return False
        if end == "brain":
            return BRAIN.fullmatch(path) is not None and ".." not in path
        return end.isdigit() and int(end) > time.time()

    def blocked(self, who: str) -> bool:
        recent = [t for t in self.wrong.get(who, []) if _clock() - t < WAIT]
        if recent:
            self.wrong[who] = recent
        else:
            self.wrong.pop(who, None)
        return len(recent) >= TRIES


def _name(address: str) -> str:
    """The host's name without its port (a proxy may drop the port)."""
    return (urlsplit(address if "//" in address else f"//{address}").hostname or "").lower()


def from_another_site(headers) -> bool:
    """A page of another website asks for this in the user's browser. Programs send no Origin; a browser always does."""
    origin, site = headers.get("origin"), headers.get("sec-fetch-site")
    if site in ("same-origin", "none") or not origin:
        return site == "cross-site"
    return _name(origin) not in {_name(h) for k in ("host", "x-forwarded-host") for h in headers.get(k, "").split(",") if h.strip()}


class Gate:
    """Before anything else in the app sees the request: refuses changes asked for by another website, and asks for the login."""

    def __init__(self, app, access: Access):
        self.app, self.access = app, access

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http" and scope["method"] not in ("GET", "HEAD", "OPTIONS") and from_another_site(Headers(scope=scope)):
            return await JSONResponse({"detail": "Refused: this came from another website. Behind a proxy? Let it pass the Host header on."}, 403)(scope, receive, send)
        if scope["type"] not in ("http", "websocket") or self.access.allows(HTTPConnection(scope).cookies.get(COOKIE, ""), scope["path"]):
            return await self.app(scope, receive, send)
        if scope["type"] == "websocket":
            return await send({"type": "websocket.close", "code": 1008})
        path = scope["path"]
        api = path.startswith("/api/") or scope["method"] not in ("GET", "HEAD")
        answer = JSONResponse({"detail": "Log in first"}, 401) if api else _page(path)
        await answer(scope, receive, send)


def _page(to: str, problem: str = "", status: int = 401) -> HTMLResponse:
    note = f'<p role="alert">{html.escape(problem)}</p>' if problem else ""
    return HTMLResponse(PAGE.replace("{to}", quote(to, safe="/")).replace("{note}", note), status, headers={"Cache-Control": "no-store"})


def _inside(to: str) -> str:
    """Only a page of this app, never another site."""
    return to if re.fullmatch(r"/(?![/\\])[\w/.?=&%-]*", to) else "/"


class PasswordIn(BaseModel):
    new: str = Field(max_length=200)      # empty: no password any more
    current: str = Field(default="", max_length=200)


def make_access_router(access: Access) -> APIRouter:
    r = APIRouter(prefix="/api/access")

    def who(request: Request) -> str:
        return request.client.host if request.client else ""

    def let_in(request: Request, answer):
        secure = request.url.scheme == "https" or request.headers.get("x-forwarded-proto") == "https"
        answer.set_cookie(COOKIE, access.cookie(), max_age=DAYS * 86400, httponly=True, samesite="lax", secure=secure)
        return answer

    @r.get("")
    def state():
        return {"password": access.saved is not None}

    @r.post("/login")
    async def login(request: Request, to: str = "/"):
        to = _inside(to)
        if access.saved is None:
            return RedirectResponse(to, 303)
        if access.blocked(who(request)):
            return _page(to, f"Too many wrong passwords. Try again in {WAIT // 60} minutes.", 429)
        body = b""
        async for part in request.stream():
            body += part
            if len(body) > 4096:
                raise HTTPException(413, "Too long")
        password = parse_qs(body.decode("utf-8", "replace")).get("password", [""])[0]
        if access.blocked(who(request)):          # others sent at the same moment
            return _page(to, f"Too many wrong passwords. Try again in {WAIT // 60} minutes.", 429)
        access.wrong.setdefault(who(request), []).append(_clock())       # counted before it is checked, taken back when it is right
        if not await run_in_threadpool(access.is_right, password):
            return _page(to, "That is not the password.")
        access.wrong.pop(who(request), None)
        return let_in(request, RedirectResponse(to, 303))

    @r.post("/password")
    def change(body: PasswordIn, request: Request):
        if body.new and len(body.new) < SHORTEST:
            raise HTTPException(422, f"Use at least {SHORTEST} characters")
        if access.saved is not None:
            if access.blocked(who(request)):
                raise HTTPException(429, f"Too many wrong passwords. Try again in {WAIT // 60} minutes.")
            access.wrong.setdefault(who(request), []).append(_clock())
            if not access.is_right(body.current):
                raise HTTPException(403, "That is not the present password")
            access.wrong.pop(who(request), None)
        access.set(body.new)
        answer = JSONResponse({"password": access.saved is not None})
        return let_in(request, answer) if access.saved else answer

    return r


PAGE = """<!doctype html><html lang="en"><head><meta charset="utf-8"><title>TRADING-V2</title>
<meta name="viewport" content="width=device-width, initial-scale=1"><meta name="color-scheme" content="light dark"><link rel="icon" href="/favicon.svg">
<style>
:root{--bg:#f5f6f9;--card:#fff;--line:#d9dee8;--text:#1b2333;--dim:#5d6880;--accent:#946817;--ink:#fff;--bad:#b3261e}
@media(prefers-color-scheme:dark){:root{--bg:#0b0f17;--card:#121926;--line:#273247;--text:#eef1f7;--dim:#94a0b8;--accent:#d8a856;--ink:#1b1305;--bad:#fb7185}}
body{margin:0;min-height:100vh;display:grid;place-items:center;background:var(--bg);color:var(--text);font:16px/1.5 system-ui,sans-serif}
form{box-sizing:border-box;width:min(22rem,calc(100vw - 2rem));padding:1.75rem;border:1px solid var(--line);border-radius:14px;background:var(--card)}
h1{margin:0 0 1.25rem;font-size:1.15rem}label{display:block;font-size:.875rem;color:var(--dim)}
input,button{box-sizing:border-box;width:100%;margin-top:.375rem;padding:.7rem .8rem;border-radius:9px;font:inherit}
input{border:1px solid var(--line);background:var(--bg);color:var(--text)}button{margin-top:1rem;border:0;background:var(--accent);color:var(--ink);font-weight:600;cursor:pointer}
input:focus-visible,button:focus-visible{outline:2px solid var(--accent);outline-offset:2px}p{margin:.75rem 0 0;font-size:.875rem;color:var(--bad)}
</style></head><body><form method="post" action="/api/access/login?to={to}"><h1>TRADING-V2</h1>
<label>Password<input type="password" name="password" autocomplete="current-password" required autofocus></label>{note}
<button>Log in</button></form></body></html>"""


def main(args: list[str]) -> None:
    from app.api import DEFAULT_DATA
    if args != ["remove"]:
        sys.exit("Usage: python -m app.access remove")
    Access(Path(os.environ.get("TV2_DATA_DIR") or DEFAULT_DATA) / "trading.db").set("")
    print(f"Password removed at {datetime.now(UTC):%H:%M} UTC. Restart the app.")


if __name__ == "__main__":
    main(sys.argv[1:])
