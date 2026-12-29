from runtime import SITE
import base64
import hashlib
import secrets
import time
from urllib.parse import urlencode

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import RedirectResponse

from settings import (
    BASE, authenticate,
    load_settings,
    save_settings,
    verify_csrf
)

router = APIRouter(prefix="/settings/google")

REDIRECT_URI = (
    "http://localhost:18080/settings/google/callback"
)

AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
API_URL = "https://www.googleapis.com/calendar/v3"

SCOPES = [
    "https://www.googleapis.com/auth/calendar.calendarlist.readonly",
    "https://www.googleapis.com/auth/calendar.events.readonly"
]

pending = {}


def token_request(payload):
    try:
        response = httpx.post(
            TOKEN_URL,
            data=payload,
            timeout=20
        )
        response.raise_for_status()
        return response.json()
    except httpx.HTTPError:
        raise HTTPException(
            400,
            "Google authorization failed. Check credentials or reconnect."
        )


def calendar_list(access_token):
    calendars = []
    page = None

    with httpx.Client(
        headers={
            "Authorization": f"Bearer {access_token}"
        },
        timeout=20
    ) as client:
        while True:
            params = {"maxResults": 250}

            if page:
                params["pageToken"] = page

            r = client.get(
                API_URL + "/users/me/calendarList",
                params=params
            )
            r.raise_for_status()

            result = r.json()

            calendars.extend(
                item for item in result.get("items", [])
                if item.get("accessRole") != "freeBusyReader"
            )

            page = result.get("nextPageToken")

            if not page:
                break

    return calendars


def refresh_access(account, config):
    result = token_request({
        "client_id": config["google_client_id"],
        "client_secret": config["google_client_secret"],
        "refresh_token": account["refresh_token"],
        "grant_type": "refresh_token"
    })

    return result["access_token"]


@router.get("/config")
def google_config(_=Depends(authenticate)):
    config = load_settings()

    return {
        "client_id": config.get("google_client_id", ""),
        "secret_saved": bool(
            config.get("google_client_secret")
        ),
        "redirect_uri": REDIRECT_URI,
        "accounts": [
            {
                "id": account_id,
                "name": account.get("name", account_id)
            }
            for account_id, account in
            config.get("google_accounts", {}).items()
        ],
        "selected_calendars": config.get(
            "google_selected_calendars", []
        ),
        "lookahead": config.get("calendar_lookahead", 30),
        "max_events": config.get("calendar_max_events", 12),
        "next_recurring_only": config.get(
            "calendar_next_recurring_only", True
        )
    }


@router.post("/credentials")
async def credentials(
    request: Request,
    _=Depends(authenticate)
):
    verify_csrf(request)
    body = await request.json()
    config = load_settings()

    client_id = str(body.get("client_id", "")).strip()
    client_secret = str(body.get("client_secret", "")).strip()

    if not client_id.endswith(".apps.googleusercontent.com"):
        raise HTTPException(400, "Invalid Google client ID")

    if config.get("google_accounts") and (
        client_id != config.get("google_client_id")
        or (
            client_secret
            and client_secret != config.get("google_client_secret")
        )
    ):
        raise HTTPException(
            400,
            "Disconnect existing Google accounts before changing credentials."
        )

    if not client_secret:
        client_secret = config.get("google_client_secret", "")

    if not client_secret:
        raise HTTPException(400, "Client secret required")

    save_settings({
        "google_client_id": client_id,
        "google_client_secret": client_secret
    })

    return {"saved": True}


@router.post("/connect")
async def connect(
    request: Request,
    _=Depends(authenticate)
):
    verify_csrf(request)
    config = load_settings()

    if not config.get("google_client_secret"):
        raise HTTPException(
            400, "Save OAuth credentials first"
        )

    now = time.time()

    for key, value in list(pending.items()):
        if now - value["created"] > 600:
            pending.pop(key, None)

    state = secrets.token_urlsafe(32)
    verifier = secrets.token_urlsafe(64)

    challenge = base64.urlsafe_b64encode(
        hashlib.sha256(verifier.encode()).digest()
    ).decode().rstrip("=")

    pending[state] = {
        "verifier": verifier,
        "created": now
    }

    params = {
        "client_id": config["google_client_id"],
        "redirect_uri": REDIRECT_URI,
        "response_type": "code",
        "scope": " ".join(SCOPES),
        "access_type": "offline",
        "prompt": "consent select_account",
        "state": state,
        "code_challenge": challenge,
        "code_challenge_method": "S256"
    }

    return {
        "url": AUTH_URL + "?" + urlencode(params)
    }


@router.get("/callback")
def callback(
    state: str = "",
    code: str = "",
    error: str = "",
    _=Depends(authenticate)
):
    flow = pending.pop(state, None)

    if not flow or time.time() - flow["created"] > 600:
        raise HTTPException(
            400, "OAuth session expired. Connect again."
        )

    if error or not code:
        raise HTTPException(400, "Google authorization declined")

    config = load_settings()

    tokens = token_request({
        "code": code,
        "client_id": config["google_client_id"],
        "client_secret": config["google_client_secret"],
        "redirect_uri": REDIRECT_URI,
        "grant_type": "authorization_code",
        "code_verifier": flow["verifier"]
    })

    granted = set(tokens.get("scope", "").split())

    if not set(SCOPES).issubset(granted):
        raise HTTPException(
            400, "Required calendar permissions were not granted"
        )

    try:
        calendars = calendar_list(tokens["access_token"])
    except httpx.HTTPStatusError as exc:
        try:
            error = exc.response.json().get("error", {})
            message = error.get("message", "Unknown API error")
            reason = error.get("status", "")
        except (ValueError, AttributeError):
            message = "Unable to parse Google API response"
            reason = ""

        raise HTTPException(
            400,
            f"Google Calendar API HTTP {exc.response.status_code}: "
            f"{reason} - {message}"
        )
    except httpx.RequestError as exc:
        raise HTTPException(
            502,
            f"Google Calendar connection failed: {type(exc).__name__}"
        )

    primary = next(
        (c for c in calendars if c.get("primary")),
        None
    )

    if not primary:
        raise HTTPException(
            400, "Primary calendar not found"
        )

    account_id = primary["id"]
    accounts = config.get("google_accounts", {})

    refresh_token = tokens.get("refresh_token") or (
        accounts.get(account_id, {}).get("refresh_token")
    )

    if not refresh_token:
        raise HTTPException(
            400, "No refresh token received. Reauthorize."
        )

    accounts[account_id] = {
        "name": account_id,
        "refresh_token": refresh_token
    }

    save_settings({"google_accounts": accounts})

    return RedirectResponse(
        "/settings/#calendars",
        status_code=303
    )


@router.get("/calendars")
def discover_calendars(_=Depends(authenticate)):
    config = load_settings()
    accounts = config.get("google_accounts", {})
    calendars = []
    errors = []

    for account_id, account in accounts.items():
        try:
            access = refresh_access(account, config)

            for item in calendar_list(access):
                calendars.append({
                    "account": account_id,
                    "id": item["id"],
                    "name": item.get("summaryOverride")
                        or item.get("summary", item["id"]),
                    "primary": item.get("primary", False)
                })

        except Exception:
            errors.append(account_id)

    return {
        "calendars": calendars,
        "errors": errors
    }


@router.post("/selection")
async def selection(
    request: Request,
    _=Depends(authenticate)
):
    verify_csrf(request)

    body = await request.json()
    config = load_settings()
    accounts = config.get("google_accounts", {})

    selected = body.get(
        "calendars",
        config.get("google_selected_calendars", [])
    )

    if not isinstance(selected, list):
        raise HTTPException(400, "Invalid calendar selection")

    clean = []

    for item in selected:
        if (
            item.get("account") not in accounts
            or not item.get("id")
            or item.get("owner") not in (
                *SITE["owners"], "Shared"
            )
        ):
            raise HTTPException(400, "Invalid calendar selection")

        clean.append({
            "account": item["account"],
            "id": item["id"],
            "name": item.get("name", item["id"]),
            "owner": item["owner"]
        })

    try:
        lookahead = int(body.get("lookahead", 30))
        max_events = int(body.get("max_events", 12))
    except (TypeError, ValueError):
        raise HTTPException(400, "Invalid agenda preferences")

    if lookahead not in (7, 14, 30, 60):
        raise HTTPException(400, "Invalid lookahead")

    if max_events not in (4, 6, 8, 10, 12):
        raise HTTPException(400, "Invalid event limit")

    save_settings({
        "google_selected_calendars": clean,
        "calendar_lookahead": lookahead,
        "calendar_max_events": max_events,
        "calendar_next_recurring_only": bool(
            body.get("next_recurring_only", True)
        )
    })

    return {"saved": True}


@router.post("/disconnect")
async def disconnect(
    request: Request,
    _=Depends(authenticate)
):
    verify_csrf(request)
    body = await request.json()
    account_id = body.get("account")
    config = load_settings()

    accounts = config.get("google_accounts", {})
    account = accounts.get(account_id)

    if not account:
        raise HTTPException(404, "Account not found")

    try:
        response = httpx.post(
            "https://oauth2.googleapis.com/revoke",
            data={"token": account["refresh_token"]},
            timeout=15
        )
        response.raise_for_status()
    except httpx.HTTPError:
        raise HTTPException(
            502, "Google token revocation failed; try again"
        )

    accounts.pop(account_id)

    save_settings({
        "google_accounts": accounts,
        "google_selected_calendars": [
            item for item in
            config.get("google_selected_calendars", [])
            if item["account"] != account_id
        ]
    })

    return {"disconnected": True}


@router.get("/display-preferences")
def display_preferences(_=Depends(authenticate)):
    import json
    from pathlib import Path

    config = load_settings()
    path = Path(
        BASE / "data/private/calendar_cache.json"
    )

    cache = json.loads(path.read_text()) if path.exists() else {}
    series = {}

    for event in cache.get("events", []):
        key = event.get("series")

        if key:
            series[key] = {
                "id": key,
                "title": event["title"],
                "owner": event["owner"]
            }

    return {
        "compact": config.get(
            "calendar_compact_recurring", True
        ),
        "private_mode": config.get(
            "calendar_private_mode", "busy"
        ),
        "cell_titles": config.get(
            "calendar_cell_titles", 3
        ),
        "excluded": config.get(
            "calendar_excluded_series", []
        ),
        "series": sorted(
            series.values(),
            key=lambda item: item["title"].lower()
        )
    }


@router.post("/display-preferences")
async def save_display_preferences(
    request: Request,
    _=Depends(authenticate)
):
    verify_csrf(request)
    body = await request.json()

    mode = body.get("private_mode", "busy")
    titles = body.get("cell_titles", 3)
    excluded = body.get("excluded", [])

    if mode not in ("busy", "hide"):
        raise HTTPException(400, "Invalid privacy preference")

    if titles not in (1, 2, 3):
        raise HTTPException(400, "Invalid title count")

    if not isinstance(excluded, list) or not all(
        isinstance(item, str) for item in excluded
    ):
        raise HTTPException(400, "Invalid excluded series")

    save_settings({
        "calendar_compact_recurring": bool(
            body.get("compact", True)
        ),
        "calendar_private_mode": mode,
        "calendar_cell_titles": titles,
        "calendar_excluded_series": excluded
    })

    return {"saved": True}
