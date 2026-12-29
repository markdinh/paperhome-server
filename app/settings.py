from runtime import BASE, SITE
import sys
from html import escape
import json
import secrets
import sqlite3
import os
from pathlib import Path
from urllib.parse import urlsplit

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.security import HTTPBasic, HTTPBasicCredentials

router = APIRouter(prefix="/settings")
security = HTTPBasic()


DB = BASE / "data/private/settings.db"
from runtime import PASSWORD
CSRF = secrets.token_urlsafe(32)


def authenticate(credentials: HTTPBasicCredentials = Depends(security)):
    try:
        expected = PASSWORD.read_text().strip()
    except OSError:
        raise HTTPException(503, "Run tools/setup.py before starting the server")
    if not expected:
        raise HTTPException(503, "Admin password not configured")

    if not (
        secrets.compare_digest(
            credentials.username.encode(), b"admin"
        )
        and secrets.compare_digest(
            credentials.password.encode(), expected.encode()
        )
    ):
        raise HTTPException(
            status_code=401,
            detail="Invalid credentials",
            headers={"WWW-Authenticate": "Basic"}
        )


def connect_db():
    os.umask(0o077)
    DB.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    conn = sqlite3.connect(DB)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS settings (
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL
        )
    """)
    return conn


def load_settings():
    conn = connect_db()
    try:
        return {
            key: json.loads(value)
            for key, value in conn.execute(
                "SELECT key, value FROM settings"
            )
        }
    finally:
        conn.close()


def save_settings(values):
    conn = connect_db()
    try:
        for key, value in values.items():
            conn.execute(
                "INSERT INTO settings VALUES (?, ?) "
                "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                (key, json.dumps(value))
            )
        conn.commit()
    finally:
        conn.close()


def verify_csrf(request):
    if not secrets.compare_digest(
        request.headers.get("X-PaperHome-CSRF", ""), CSRF
    ):
        raise HTTPException(403, "Invalid request token")


def local_feed_options():
    from guest import LOCAL_FEEDS
    return "".join(f"<option>{escape(name)}</option>" for name in LOCAL_FEEDS)


@router.get("/", response_class=HTMLResponse)
def settings_page(_=Depends(authenticate)):
    return HTMLResponse(
        (BASE / "templates/settings.html")
        .read_text()
        .replace("__CSRF__", CSRF)
        .replace("__LOCAL_FEED_OPTIONS__", local_feed_options())
        .replace("__OWNERS__", json.dumps([*SITE["owners"], "Shared"]).replace("<", r"\u003c"))
        .replace("__PLACE_JS__", json.dumps(SITE["location"]).replace("<", r"\u003c"))
        .replace("__PLACE__", escape(SITE["location"]))
        .replace("__ZONE__", escape(SITE["timezone"]))
        .replace("__SHOP_URL__", escape(SITE["public_shop"]))
        .replace("__SHOP_HOST__", escape(urlsplit(SITE["public_shop"]).netloc))
        .replace("__VERSION__", (BASE / "VERSION").read_text().strip()),
        headers={"Cache-Control": "no-store"}
    )


@router.get("/api/config")
def get_config(_=Depends(authenticate)):
    config = load_settings()
    return JSONResponse(
        {
            "ha_url": config.get("ha_url", ""),
            "ha_token_saved": bool(config.get("ha_token")),
            "weather_entity": config.get("weather_entity", ""),
            "grocery_entities": config.get("grocery_entities", [])
        },
        headers={"Cache-Control": "no-store"}
    )


@router.post("/api/ha/test")
async def test_ha(request: Request, _=Depends(authenticate)):
    verify_csrf(request)
    body = await request.json()
    config = load_settings()

    url = str(body.get("ha_url", "")).strip().rstrip("/")
    token = str(body.get("ha_token", "")).strip()
    if not token:
        # Never send the saved token anywhere but the saved Home Assistant address.
        if url != config.get("ha_url", "").strip().rstrip("/"):
            raise HTTPException(400, "Enter the token again to use a different Home Assistant address")
        token = config.get("ha_token", "")

    parsed = urlsplit(url)

    if (
        parsed.scheme not in ("http", "https")
        or not parsed.hostname
        or parsed.username
        or parsed.password
        or parsed.query
        or parsed.fragment
        or parsed.path
        or not token
    ):
        raise HTTPException(400, "Valid HA URL and token required")

    try:
        async with httpx.AsyncClient(
            timeout=15,
            follow_redirects=False,
            trust_env=False,
            headers={"Authorization": f"Bearer {token}"}
        ) as client:
            response = await client.get(url + "/api/states")
            response.raise_for_status()
            states = response.json()
    except httpx.HTTPStatusError as exc:
        raise HTTPException(
            400, f"Home Assistant returned HTTP {exc.response.status_code}"
        )
    except (httpx.HTTPError, ValueError):
        raise HTTPException(400, "Unable to connect to Home Assistant")

    entities = {"weather": [], "todo": [], "calendar": []}

    for entity in states:
        entity_id = entity["entity_id"]
        domain = entity_id.split(".")[0]

        if domain in entities:
            entities[domain].append({
                "id": entity_id,
                "name": entity.get("attributes", {}).get(
                    "friendly_name", entity_id
                )
            })

    for items in entities.values():
        items.sort(key=lambda item: item["name"].lower())

    return {"connected": True, "entities": entities}


@router.post("/api/ha/save")
async def save_ha(request: Request, _=Depends(authenticate)):
    verify_csrf(request)
    body = await request.json()

    # Verify connectivity before saving credentials.
    result = await test_ha(request, _)

    weather = body.get("weather_entity", "")
    groceries = body.get("grocery_entities", [])

    if weather and weather not in [
        e["id"] for e in result["entities"]["weather"]
    ]:
        raise HTTPException(400, "Invalid weather entity")

    if not isinstance(groceries, list) or any(
        item not in [e["id"] for e in result["entities"]["todo"]]
        for item in groceries
    ):
        raise HTTPException(400, "Invalid grocery entities")

    config = {
        "ha_url": body["ha_url"].strip().rstrip("/"),
        "weather_entity": weather,
        "grocery_entities": groceries
    }

    if body.get("ha_token"):
        config["ha_token"] = body["ha_token"].strip()

    save_settings(config)

    return {"saved": True}


@router.get("/api/sync/status")
def sync_status(_=Depends(authenticate)):
    cache = BASE / "data/private/ha_cache.json"

    if not cache.exists():
        return {"ready": False}

    data = json.loads(cache.read_text())

    return {
        "ready": True,
        "last_attempt": data.get("last_attempt"),
        "last_success": data.get("last_success"),
        "weather_updated": data.get("weather_updated"),
        "errors": data.get("errors", {})
    }


@router.post("/api/sync/run")
async def sync_and_render(
    request: Request,
    _=Depends(authenticate)
):
    verify_csrf(request)

    import asyncio
    import fcntl
    import subprocess

    def run():
        lock_path = BASE / "data/private/sync.lock"

        with lock_path.open("a") as lock:
            try:
                fcntl.flock(
                    lock,
                    fcntl.LOCK_EX | fcntl.LOCK_NB
                )
            except BlockingIOError:
                raise HTTPException(
                    409, "Synchronization already running"
                )

            logs = []

            for script in ["ha_sync.py", "calendar_sync.py", "render.py"]:
                result = subprocess.run(
                    [
                        sys.executable,
                        str(BASE / "app" / script)
                    ],
                    cwd=BASE / "app",
                    capture_output=True,
                    text=True,
                    timeout=180
                )

                if result.returncode != 0:
                    raise HTTPException(
                        500, f"{script} failed; check service logs"
                    )

                logs.append(result.stdout.strip())

            cache = json.loads(
                (BASE / "data/private/ha_cache.json")
                .read_text()
            )

            calendar_cache = json.loads(
                (BASE / "data/private/calendar_cache.json")
                .read_text()
            )

            errors = {
                **cache.get("errors", {}),
                **calendar_cache.get("errors", {})
            }

            return {
                "success": not bool(errors),
                "rendered": True,
                "errors": errors,
                "output": "\n".join(logs)
            }

    try:
        return await asyncio.to_thread(run)
    except subprocess.TimeoutExpired:
        raise HTTPException(504, "Synchronization timed out")
