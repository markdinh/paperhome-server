from runtime import SITE
import json

from datetime import datetime, timedelta, time
from pathlib import Path
from zoneinfo import ZoneInfo

from settings import load_settings

from runtime import BASE
CACHE = BASE / "data/private/calendar_cache.json"
TZ = ZoneInfo(SITE["timezone"])


CACHE = BASE / "data/private/calendar_cache.json"
def activity(date, events):
    """Calculate marks before limiting titles or collapsing recurring events."""
    evening = datetime.combine(date, time(17), TZ)
    timed = sorted((e["start_dt"], e["end_dt"]) for e in events
                   if not e["all_day"] and e["start_dt"] < e["end_dt"])
    marks = []
    if events:
        marks.append("occupied")
    if len(events) > 1:
        marks.append("weekend" if date.weekday() >= 5 else "busy")
    if any(end > evening for start, end in timed):
        marks.append("late")
    if any(start < previous_end for (_, previous_end), (start, _) in zip(timed, timed[1:])):
        marks.append("overlap")
    return " ".join(marks)


def build_calendar(now):
    today = now.date()
    config = load_settings()

    cached = (
        json.loads(CACHE.read_text())
        if CACHE.exists() else {}
    )

    selected = {
        json.dumps([item["account"], item["id"]]): item
        for item in config.get(
            "google_selected_calendars", []
        )
    }

    # Rebuild from selected sources so deselected calendars
    # do not remain visible after a settings change.
    from calendar_sync import deduplicate

    events = []

    for key, item in selected.items():
        source = cached.get("sources", {}).get(key, {})

        for raw in source.get("events", []):
            event = dict(raw)
            event["owner"] = item["owner"]
            events.append(event)

    if not selected:
        demo = json.loads((BASE / "data/dashboard.json").read_text())
        if demo.get("demo_mode"):
            for i, item in enumerate(demo.get("events", [])):
                start = datetime.combine(today + timedelta(days=item["offset"]), time(10), TZ)
                events.append(dict(identity=f"demo-{i}", series=None, title=item["title"],
                                   private=False, owner=item.get("owner","Shared"),
                                   start=start.isoformat(), end=(start+timedelta(hours=1)).isoformat(),
                                   all_day=False))
    events = deduplicate(events)

    # PaperHome v0.6 calendar filters
    excluded = set(config.get("calendar_excluded_series", []))
    private_mode = config.get("calendar_private_mode", "busy")
    compact = config.get("calendar_compact_recurring", True)
    max_titles = config.get("calendar_cell_titles", 3)

    events = [
        e for e in events
        if e.get("series") not in excluded
        and not (
            private_mode == "hide"
            and e.get("private")
        )
    ]


    for event in events:
        event["start_dt"] = datetime.fromisoformat(
            event["start"]
        ).astimezone(TZ)

        event["end_dt"] = datetime.fromisoformat(
            event["end"]
        ).astimezone(TZ)

        event["date"] = event["start_dt"].date()

        if event["all_day"]:
            event["time"] = "All day"
        else:
            event["time"] = event["start_dt"].strftime(
                "%-I:%M %p"
            )

    def overlaps_day(event, date):
        start = datetime.combine(date, time.min, TZ)
        end = datetime.combine(
            date + timedelta(days=1), time.min, TZ
        )

        return (
            event["start_dt"] < end
            and event["end_dt"] > start
        )

    calendar_days = []
    first = today - timedelta(days=(today.weekday() + 1) % 7)
    last = first + timedelta(days=27)
    for offset in range(28):
        date = first + timedelta(days=offset)
        number = date.day

        daily = [
            e for e in events
            if date and overlaps_day(e, date)
        ]
        recurring = [
            e for e in daily
            if e.get("series")
        ] if compact else []
        visible = [
            e for e in daily
            if not compact or not e.get("series")
        ]
        capacity = min(
            max_titles,
            2
        )
        hidden = max(0, len(visible) - capacity)
        if hidden:
            capacity = max(0, capacity - 1)
            hidden = len(visible) - capacity
        calendar_days.append({
            "number": number,
            "activity": activity(date, daily),
            "month": date.strftime("%b") if number == 1 else "",
            "today": date == today,
            "events": visible[:capacity],
            "hidden_count": hidden,
            "recurring_count": len(recurring),
            "recurring_owners": sorted({
                e["owner"] for e in recurring
            })
        })
    horizon = config.get("calendar_lookahead", 30)
    max_events = config.get("calendar_max_events", 12)

    next_only = config.get(
        "calendar_next_recurring_only", True
    )

    cutoff = datetime.combine(
        today + timedelta(days=horizon + 1),
        time.min,
        TZ
    )

    candidates = [
        e for e in events
        if e["end_dt"] > now
        and e["start_dt"] < cutoff
    ]

    candidates.sort(
        key=lambda e: (
            max(e["start_dt"], now),
            not e["all_day"]
        )
    )

    upcoming = []
    seen_series = set()

    for event in candidates:
        series = event.get("series")

        if next_only and series:
            if series in seen_series:
                continue
            seen_series.add(series)

        row = dict(event)

        if overlaps_day(event, today):
            row["label"] = "Today"
            row["is_today"] = True

            if (
                event["start_dt"] < now
                and not event["all_day"]
            ):
                row["time"] = "In progress"

        elif event["date"] == today + timedelta(days=1):
            row["label"] = "Tomorrow"
            row["is_today"] = False

        else:
            row["label"] = event["date"].strftime(
                "%a, %b %-d"
            )
            row["is_today"] = False

        upcoming.append(row)

    return {
        "calendar_days": calendar_days,
        "month_label": f"{first:%b %-d} – {last:%b %-d, %Y}",
        "calendar_weeks": len(calendar_days) // 7,
        "today_events": [],
        "countdown_candidates": upcoming,
        "upcoming_events": upcoming[:max_events],
        "agenda_count": len(upcoming),
        "agenda_hidden_count": max(
            0, len(upcoming) - max_events
        ),
        "calendar_lookahead": horizon,
        "calendar_updated": cached.get("last_success"),
        "calendar_errors": cached.get("errors", {}),
        "calendar_ready": bool(
            cached.get("last_success")
        )
    }
