from runtime import SITE
import json
from datetime import datetime, timedelta, time
from pathlib import Path
from urllib.parse import quote
from zoneinfo import ZoneInfo

import httpx

from settings import load_settings
from google_calendar import refresh_access, API_URL

from runtime import BASE
CACHE = BASE / "data/private/calendar_cache.json"
TZ = ZoneInfo(SITE["timezone"])


CACHE = BASE / "data/private/calendar_cache.json"
def parse_date(value):
    if "dateTime" in value:
        dt = datetime.fromisoformat(
            value["dateTime"].replace("Z", "+00:00")
        )
        if dt.tzinfo is None:
            dt = dt.replace(
                tzinfo=ZoneInfo(
                    value.get("timeZone", SITE["timezone"])
                )
            )
        return dt.astimezone(TZ)

    return datetime.fromisoformat(
        value["date"]
    ).replace(tzinfo=TZ)


def normalize(event, selected):
    if event.get("status") == "cancelled":
        return None

    if any(
        a.get("self") and a.get("responseStatus") == "declined"
        for a in event.get("attendees", [])
    ):
        return None

    if not event.get("start") or not event.get("end"):
        return None

    start = parse_date(event["start"])
    end = parse_date(event["end"])

    all_day = "date" in event["start"]
    private = event.get("visibility") in (
        "private", "confidential"
    )

    uid = event.get("iCalUID")
    original = event.get(
        "originalStartTime", event["start"]
    )

    occurrence = parse_date(original).isoformat()

    identity = (
        f"{uid}|{occurrence}"
        if uid else
        f"{selected['id']}|{event['id']}"
    )

    recurring = event.get("recurringEventId")

    series = (
        uid or f"{selected['id']}|{recurring}"
        if recurring else None
    )

    return {
        "identity": identity,
        "series": series,
        "title": (
            "Busy" if private
            else event.get("summary") or "Busy"
        ),
        "private": private,
        "owner": selected["owner"],
        "start": start.isoformat(),
        "end": end.isoformat(),
        "all_day": all_day
    }


def fetch_events(client, selected, access, start, end):
    events = []
    page = None

    calendar_id = quote(selected["id"], safe="")

    while True:
        params = {
            "timeMin": start.isoformat(),
            "timeMax": end.isoformat(),
            "singleEvents": "true",
            "showDeleted": "false",
            "orderBy": "startTime",
            "maxResults": 2500,
            "timeZone": SITE["timezone"]
        }

        if page:
            params["pageToken"] = page

        response = client.get(
            f"{API_URL}/calendars/{calendar_id}/events",
            headers={"Authorization": f"Bearer {access}"},
            params=params
        )

        response.raise_for_status()
        result = response.json()

        for item in result.get("items", []):
            event = normalize(item, selected)
            if event:
                events.append(event)

        page = result.get("nextPageToken")

        if not page:
            break

    return events


def deduplicate(events):
    unique = {}

    for event in events:
        key = event["identity"]

        if key not in unique:
            unique[key] = dict(event)
            continue

        existing = unique[key]

        if existing["owner"] != event["owner"]:
            existing["owner"] = "Shared"

        if event["private"]:
            existing["title"] = "Busy"
            existing["private"] = True

        if event["series"] and not existing["series"]:
            existing["series"] = event["series"]

    # Separate invitations can have different Google IDs. Match only
    # across owners, preserving distinct appointments and private blocks.
    rows = []
    by_slot = {}
    for event in unique.values():
        title = " ".join(event["title"].casefold().replace("’", "'").split())
        slot = (title, event["start"], event["end"], event["all_day"])
        other = by_slot.get(slot)
        if other and not event["private"] and other["owner"] != event["owner"]:
            other["owner"] = "Shared"
            continue
        rows.append(event)
        if not event["private"] and title not in ("", "busy"):
            by_slot[slot] = event

    return sorted(
        rows,
        key=lambda e: (
            e["start"],
            not e["all_day"],
            e["title"]
        )
    )


def sync():
    config = load_settings()
    selected = config.get("google_selected_calendars", [])
    accounts = config.get("google_accounts", {})

    now = datetime.now(TZ)
    today = now.date()

    start = datetime.combine(
        today - timedelta(days=(today.weekday() + 1) % 7), time.min, TZ
    )

    horizon = config.get("calendar_lookahead", 30)

    end = datetime.combine(
        max(
            start.date() + timedelta(days=28),
            today + timedelta(days=horizon + 1)
        ),
        time.min,
        TZ
    )

    cache = (
        json.loads(CACHE.read_text())
        if CACHE.exists() else {}
    )

    sources = cache.get("sources", {})
    updated = {}
    errors = {}
    tokens = {}

    with httpx.Client(
        timeout=30,
        follow_redirects=False,
        trust_env=False
    ) as client:

        for item in selected:
            account_id = item["account"]
            key = json.dumps([account_id, item["id"]])

            try:
                if account_id not in tokens:
                    tokens[account_id] = refresh_access(
                        accounts[account_id], config
                    )

                events = fetch_events(
                    client,
                    item,
                    tokens[account_id],
                    start,
                    end
                )

                updated[key] = {
                    "events": events,
                    "updated": now.isoformat()
                }

                print(
                    f"Calendar synced: {item['owner']}, "
                    f"{len(events)} occurrences"
                )

            except Exception as exc:
                errors[key] = type(exc).__name__

                if key in sources:
                    updated[key] = sources[key]

                print(
                    f"Calendar sync failed: "
                    f"{item['owner']}; "
                    "retaining previous data if available."
                )

    combined = []

    for item in selected:
        key = json.dumps([
            item["account"], item["id"]
        ])

        for event in updated.get(key, {}).get("events", []):
            event = dict(event)
            event["owner"] = item["owner"]
            combined.append(event)

    events = deduplicate(combined)

    result = {
        "sources": updated,
        "events": events,
        "errors": errors,
        "last_attempt": now.isoformat(),
        "last_success": (
            now.isoformat() if not errors
            else cache.get("last_success")
        )
    }

    tmp = CACHE.with_suffix(".tmp")
    tmp.write_text(json.dumps(result, indent=2))
    tmp.replace(CACHE)

    print(
        f"Google Calendar: {len(events)} unique occurrences "
        f"from {len(selected)} selected calendars"
    )

    return result


if __name__ == "__main__":
    sync()
