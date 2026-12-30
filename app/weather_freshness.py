"""Say how old the shown weather is once it stops being current."""
from datetime import datetime

STALE_AFTER = 3 * 3600


def updated_at(cache):
    try:
        return datetime.fromisoformat(cache.get("weather_updated") or "")
    except (TypeError, ValueError):
        return None


def stale_label(cache, now):
    """'' while weather is under 3 hours old, else e.g. 'Weather as of 9:00 AM'."""
    if not cache.get("weather"):
        return ""
    updated = updated_at(cache)
    if updated is None:
        return "Weather time unknown"
    if updated.tzinfo is None and now.tzinfo is not None:
        updated = updated.replace(tzinfo=now.tzinfo)
    if 0 <= (now - updated).total_seconds() <= STALE_AFTER:
        return ""
    local = updated.astimezone(now.tzinfo) if now.tzinfo else updated
    clock = local.strftime("%-I:%M %p")
    if local.date() == now.date():
        return f"Weather as of {clock}"
    return f"Weather as of {local.strftime('%a')} {clock}"


def age_text(cache, now):
    """Short age for logs, e.g. 'cached from 09:00, 4.5 h old'."""
    updated = updated_at(cache)
    if updated is None:
        return "no cached time"
    if updated.tzinfo is None and now.tzinfo is not None:
        updated = updated.replace(tzinfo=now.tzinfo)
    hours = (now - updated).total_seconds() / 3600
    return f"cached from {updated.strftime('%Y-%m-%d %H:%M')}, {hours:.1f} h old"
