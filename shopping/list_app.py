"""The guest-facing service has no access to PaperHome settings or calendars."""
import hashlib
import hmac
import json
import logging
import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timedelta
from pathlib import Path
from uuid import uuid4
from zoneinfo import ZoneInfo

from fastapi import FastAPI, Depends, HTTPException, Request, Response
from fastapi.responses import FileResponse, HTMLResponse
from html import escape
from pydantic import BaseModel, ConfigDict, Field, StrictBool

from urllib.parse import urlsplit
ROOT = Path(__file__).resolve().parent
config_path = ROOT / "public.local.json"
PUBLIC = json.loads((config_path if config_path.exists() else ROOT / "public.example.json").read_text())
# Environment first, then public.local.json, then the demo default.
ACCESS = Path(os.getenv("SHOP_ACCESS") or PUBLIC.get("shop_access") or ROOT.parent/"data/private/shop-access/current.json")
DB = Path(os.getenv("SHOP_DB") or PUBLIC.get("shop_db") or ROOT.parent/"data/private/shop/list.db")
app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)


@app.middleware("http")
async def privacy(request: Request, call_next):
    if request.method in ("POST", "PATCH"):
        size = request.headers.get("content-length", "")
        if not size.isdecimal() or len(size)>5 or int(size)>4096:
            from fastapi.responses import Response
            return Response(status_code=413)
    response = await call_next(request)
    response.headers.update({
        "Cache-Control": "no-store",
        "Referrer-Policy": "no-referrer",
        "X-Content-Type-Options": "nosniff",
        "Content-Security-Policy": "default-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'",
    })
    return response


@app.get("/")
def page():
    return HTMLResponse((ROOT/"index.html").read_text().replace("__PUBLIC_PLACE__", escape(PUBLIC["place"])))


@app.get("/list.js")
def javascript():
    return FileResponse(ROOT/"list.js", media_type="text/javascript")


@app.get("/list.css")
def css():
    return FileResponse(ROOT/"list.css", media_type="text/css")


@app.get("/manifest.webmanifest")
def manifest():
    return FileResponse(ROOT/"manifest.webmanifest", media_type="application/manifest+json")


@app.get("/icon-{size}.png")
def icon(size: int):
    if size not in (180,192,512):
        raise HTTPException(404)
    return FileResponse(ROOT/f"icon-{size}.png", media_type="image/png")


COOKIE = "__Host-paperhome-stay"


def authorize(request: Request, response: Response):
    header = request.headers.get("authorization", "")
    # Cookie requests require a non-simple header. Do not allow cross-origin scripts.
    app_request = request.headers.get("X-Guest-List") == "1"
    token = header[7:] if header.startswith("Bearer ") else ""
    if not header and app_request:
        token = request.cookies.get(COOKIE, "")
    try:
        cfg = json.loads(ACCESS.read_text())
    except (OSError, ValueError):
        cfg = {}
    today = datetime.now(ZoneInfo(PUBLIC["timezone"])).date().isoformat()
    if (not token or not cfg.get("enabled")
            or not cfg["arrival"] <= today <= cfg["departure"]
            or not hmac.compare_digest(cfg["digest"], hashlib.sha256(token.encode()).hexdigest())):
        raise HTTPException(403, "Scan the current shopping code in the guest suite.")
    # Safari copies this first-party cookie into the installed Home Screen app.
    # Every request still checks the current digest and local check-out date.
    if header and app_request and request.method == "GET" and request.url.hostname == urlsplit(PUBLIC["public_shop"]).hostname:
        end = datetime.fromisoformat(cfg["departure"]).replace(tzinfo=ZoneInfo(PUBLIC["timezone"])) + timedelta(days=1)
        response.set_cookie(COOKIE, token, secure=True, httponly=True, samesite="strict",
                            path="/", max_age=max(1,int(end.timestamp()-datetime.now().timestamp())))
    return cfg["stay"]


@contextmanager
def transaction(stay):
    conn = sqlite3.connect(DB, timeout=5)
    try:
        with conn:
            conn.execute("BEGIN IMMEDIATE")
            conn.execute("""CREATE TABLE IF NOT EXISTS items(
              id TEXT PRIMARY KEY, stay TEXT NOT NULL, name TEXT NOT NULL, done INTEGER NOT NULL DEFAULT 0)""")
            # A new stay gets a clean list. Never accept a stay ID from the browser.
            yield conn
        if conn.total_changes:
            # Signal only committed writes. A rendering outage must not undo a purchase.
            try:
                os.utime(ACCESS.with_name("changed"), None)
            except OSError:
                logging.exception("Could not signal guest display refresh")
    finally:
        conn.close()


def snapshot(db, stay):
    return [dict(id=key, name=name, done=bool(done)) for key,name,done in
            db.execute("SELECT id,name,done FROM items WHERE stay=? ORDER BY rowid", (stay,))]


class Item(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    name: str = Field(min_length=1, max_length=100)


class Change(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    name: str | None = Field(default=None, min_length=1, max_length=100)
    done: StrictBool | None = None


@app.get("/api/items")
def items(stay=Depends(authorize)):
    with transaction(stay) as db:
        return snapshot(db, stay)


@app.post("/api/items")
def add(item: Item, stay=Depends(authorize)):
    with transaction(stay) as db:
        if db.execute("SELECT count(*) FROM items WHERE stay=?", (stay,)).fetchone()[0] >= 200:
            raise HTTPException(409,"Clear some checked items first.")
        db.execute("INSERT INTO items(id,stay,name) VALUES(?,?,?)", (uuid4().hex,stay,item.name))
        return snapshot(db,stay)


@app.patch("/api/items/{key}")
def edit(key: str, change: Change, stay=Depends(authorize)):
    if change.name is None and change.done is None:
        raise HTTPException(400,"Enter an item or a check state.")
    with transaction(stay) as db:
        updated=db.execute("UPDATE items SET name=coalesce(?,name), done=coalesce(?,done) WHERE stay=? AND id=?",
                           (change.name,change.done,stay,key))
        if not updated.rowcount:
            raise HTTPException(409,"Someone else cleared that item. Refresh the list.")
        return snapshot(db,stay)


@app.delete("/api/checked")
def clear_all(stay=Depends(authorize)):
    with transaction(stay) as db:
        db.execute("DELETE FROM items WHERE stay=? AND done=1", (stay,))
        return snapshot(db,stay)


@app.delete("/api/checked/{key}")
def clear_one(key: str, stay=Depends(authorize)):
    with transaction(stay) as db:
        db.execute("DELETE FROM items WHERE stay=? AND id=? AND done=1", (stay,key))
        return snapshot(db,stay)


@app.get('/dining')
def dining_page():
    return HTMLResponse((ROOT/"dining.html").read_text().replace("__PUBLIC_PLACE__", escape(PUBLIC["place"])))


@app.get('/api/dining')
def dining_data():
    try:
        data=json.loads(ACCESS.with_name('dining.json').read_text())
        return {'picks':data['picks'],'extra':data['extra']}
    except (OSError,ValueError,KeyError):
        raise HTTPException(503,'Dining guide temporarily unavailable')


@app.get('/dining.js')
def dining_js():
    return FileResponse(ROOT/'dining.js',media_type='text/javascript')


@app.get('/dining.css')
def dining_css():
    return FileResponse(ROOT/'dining.css',media_type='text/css')
