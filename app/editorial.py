"""Layout decisions for the main portrait display only."""
from datetime import timedelta
import re
import base64
import io


def photo_shading(image):
    """Sample the CSS cover crop at 35% 47%, independently above and below."""
    from PIL import ImageOps
    view = ImageOps.fit(image.convert("L"), (90, 160), centering=(0.35, 0.47))

    def shade(start, end):
        # A bright patch behind lettering matters more than average brightness.
        values = sorted(view.crop((4, start, 86, end)).tobytes())
        bright = values[int(len(values) * .90)]
        return round(max(.30, min(.89, 1 - 44 / max(1, bright))), 3)

    return {"top": shade(0, 30), "bottom": shade(105, 160)}


def evening_photo(today, *, paired=False):
    """Reuse the guest image locally. Never delay a wake for a network fetch."""
    try:
        from daily_photo import cached
        if paired:
            from evening_pair import get
            photo = get(today, False)
            if photo:
                result = shaded_portrait(photo)
                if result:
                    return result
        return shaded_portrait(cached(today, portrait=True))
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return None


def shaded_portrait(photo):
    """Apply the guest layout's contrast treatment to the selected artwork."""
    try:
        from PIL import Image
        if (not photo or not photo.get("credit")
                or not photo["image"].startswith("data:image/jpeg;base64,")):
            return None
        raw = base64.b64decode(photo["image"].split(",", 1)[1], validate=True)
        with Image.open(io.BytesIO(raw), formats=["JPEG"]) as image:
            # Reject very short or panoramic images that lose too much in portrait.
            if image.height < 700 or image.width < 480 or image.width / image.height > 1.8:
                return None
            photo["shade"] = photo_shading(image)
        return photo
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return None


# Only use destinations that can be identified from the calendar itself.
PLACES = {
    "HNL": "Oahu", "OGG": "Maui", "LIH": "Kauai", "KOA": "Kona",
    "CDG": "Paris", "ORY": "Paris", "LHR": "London", "JFK": "New York",
    "SEA": "Seattle", "SAN": "San Diego", "LAX": "Los Angeles",
    "LAS": "Las Vegas", "SFO": "San Francisco",
}
ROUTE = re.compile(r"\b([A-Z]{3})\s*(?:[Tt][Oo]|[-–—→]|->)\s*([A-Z]{3})\b")
TASK = re.compile(r"\b(reminder|today|tomorrow|pack|packing|book|booking|buy|order|renew|call|prep|plan|planning|gift|card|check.in|cancelled|canceled|pick.up|drop.off)\b", re.I)


def flight_destination(first, events):
    """Follow connected legs on the same calendar day, skipping ambiguous routes."""
    legs = []
    for event in events:
        if event["date"] != first["date"] or event.get("series"):
            continue
        title = event["title"]
        if TASK.search(title):
            continue
        match = ROUTE.search(title)
        if match and match.groups() not in legs:
            legs.append(match.groups())
    if not legs or any(a[1] != b[0] for a, b in zip(legs, legs[1:])):
        return None
    return PLACES.get(legs[-1][1])


def countdown(events, today):
    for event in events:
        days = (event["date"] - today).days
        title = event["title"].strip().replace("’", "'")
        if not 2 <= days <= 30 or TASK.search(title):
            continue
        when = f"in {days} days" if days % 7 else ("in a week" if days == 7 else f"in {days//7} weeks")
        birthday = re.fullmatch(r"(?:🎂\s*)?([^\W\d_][^\W\d_'-]{0,17})'s (?:birthday|bday)[!🎂 ]*", title, re.I)
        if birthday:
            return "Make a wish.", f"{birthday[1]}’s birthday {when}."
        if re.fullmatch(r"(?:our )?(?:wedding )?anniversary", title, re.I):
            return "Another year together.", f"Anniversary {when}."
        if title.lower() in ("christmas", "christmas day"):
            return "Christmas is coming.", f"{days} days until Christmas."
        if event.get("series"):
            continue
        if re.fullmatch(r"(?:friends|guests) (?:visiting|arrive|arriving)", title, re.I):
            return "Company’s coming.", f"Guests arrive {when}."
        if re.fullmatch(r"dinner reservation(?: at .+)?", title, re.I):
            return "A table awaits.", f"Dinner {when}."
        place = None
        if ROUTE.search(title):
            place = flight_destination(event, events)
        elif re.search(r"\b(trip|vacation|flight|honeymoon|getaway)\b", title, re.I):
            for name in [*dict.fromkeys(PLACES.values()), "Honolulu", "Hawaii"]:
                if re.fullmatch(rf"(?:(?:trip|flight|vacation) to {name}|{name} (?:vacation|trip|getaway|honeymoon))", title, re.I):
                    place = "Oahu" if name == "Honolulu" else name
                    break
        if place:
            if place in ("Oahu", "Maui", "Kauai", "Kona", "Hawaii"):
                return "Aloha awaits…", f"{place} {when}."
            return f"{place} is calling.", f"Departure {when}."
    return None


def portrait_context(data, now, night, photo_source=None):
    period = "evening" if night else "morning" if now.hour < 12 else "afternoon"
    today = now.date()
    tomorrow = today + timedelta(days=1)
    rows = data["upcoming_events"]
    remaining = [e for e in rows if e["is_today"]]
    horizon = [e for e in rows if not e["is_today"]]
    next_day = [e for e in horizon if e["date"] == tomorrow]
    candidates = data.get("countdown_candidates", horizon)
    later = countdown(candidates, today) if period != "morning" else None
    tomorrow_rows = [e for e in candidates if e["date"] == tomorrow]
    first = tomorrow_rows[0] if tomorrow_rows else None
    if first and ROUTE.search(first["title"]):
        destination = flight_destination(first, tomorrow_rows)
        if destination:
            first = dict(first, title=f"Flight to {destination}")
    week = [dict(data["weather"], day="Today")]
    for offset in range(1, 7):
        date = today + timedelta(days=offset)
        match = next((day for day in data["weather"].get("forecast", [])
                      if day.get("date") == date.isoformat() or
                      ("date" not in day and day.get("day") == date.strftime("%a"))), None)
        if match:
            week.append(match)
    forecast = next((day for day in week[1:] if day["day"] == tomorrow.strftime("%a")), {})
    groceries = [item["name"] for items in data["groceries"].values()
                 for item in items if not item["done"]]
    # Reserve room for more rows on busy days. Keep a minimum art area
    # and let the template measure overflow using the actual installed fonts.
    height = {"morning": 655, "afternoon": 1190, "evening": 1440}[period]
    if data["adaptive_layout"]:
        if period == "morning":
            load = max(len(remaining), min(5, len(horizon)))
            height += max(-230, (3 - load) * 95) - (70 if len(groceries) > 8 else 0)
        elif period == "afternoon":
            load = len(remaining) + min(3, len(next_day))
            height += max(-340, (2 - load) * 85)
        elif not next_day and not later:
            height += 100
    height += {"minimal": -120, "balanced": 0, "prominent": 100}[data["artwork_prominence"]]
    return dict(photo=(photo_source or evening_photo)(today) if night else None, week=week, forecast=forecast, period=period, date=today, remaining=remaining, horizon=horizon,
                tomorrow=next_day, high=forecast.get("high"), low=forecast.get("low"), later=later,
                first=first,
                groceries=groceries, height=height)
