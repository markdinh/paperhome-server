from runtime import BASE, CHROMIUM, SITE
import calendar
import json
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from runtime import font_uri
from jinja2 import Environment, FileSystemLoader, select_autoescape
from PIL import Image
from playwright.sync_api import sync_playwright


OUTPUT = BASE / "output"
WIDTH, HEIGHT = 1440, 2560

now = datetime.now(ZoneInfo(SITE["timezone"]))
today = now.date()

data = json.loads(
    (BASE / "data/dashboard.json").read_text()
)

data.setdefault("location", SITE["location"])
# PaperHome live data integration
live_cache = BASE / "data/private/ha_cache.json"

cached = {}
if live_cache.exists():
    cached = json.loads(live_cache.read_text())

    if "weather" in cached:
        data["weather"] = cached["weather"]

    if "groceries" in cached:
        data["groceries"] = cached["groceries"]

    data["weather_updated"] = cached.get(
        "weather_updated", ""
    )
    data["sync_errors"] = cached.get("errors", {})

from weather_freshness import stale_label
data["weather_stale"] = stale_label(cached, now)


events = []
for entry in data["events"]:
    event = dict(entry)
    event["date"] = today + timedelta(days=event["offset"])
    event["label"] = (
        "Today" if event["date"] == today
        else event["date"].strftime("%a, %b %-d")
    )
    events.append(event)

calendar_days = []
cal = calendar.Calendar(firstweekday=6)

for week in cal.monthdayscalendar(today.year, today.month):
    for number in week:
        date = today.replace(day=number) if number else None
        calendar_days.append({
            "number": number,
            "today": date == today,
            "events": [
                event for event in events
                if event["date"] == date
            ]
        })

data.update({
    "weekday": now.strftime("%A"),
    "date_label": now.strftime("%B %-d, %Y"),
    "month_label": now.strftime("%B %Y"),
    "updated": now.strftime("%-I:%M %p"),
    "calendar_days": calendar_days,
    "today_events": [
        e for e in events if e["date"] == today
    ],
    "upcoming_events": sorted(
        [e for e in events if e["date"] > today],
        key=lambda e: e["date"]
    ),
    "grocery_count": sum(
        not item["done"]
        for items in data["groceries"].values()
        for item in items
    )
})

# PaperHome live calendar integration
from calendar_view import build_calendar

data.update(build_calendar(now))

# PaperHome v0.7 rich theme assets
hero_map = {
    "sun": (BASE/"assets/themes/coastal/header_sunny.png").as_uri(),
    "rain": (BASE/"assets/themes/coastal/header_rainy.png").as_uri(),
    "cloud": (BASE/"assets/themes/coastal/header_foggy.png").as_uri()
}

weather_icon_name = data.get("weather", {}).get("icon", "cloud")

data["hero_scene"] = hero_map.get(
    weather_icon_name,
    (BASE/"assets/themes/coastal/header_foggy.png").as_uri()
)
# PaperHome artwork pack v0.7B
if str(data.get("weather", {}).get("condition", "")).lower() in ("clear", "clear-night"):
    data["hero_scene"] = (BASE/"assets/themes/coastal/header_night.png").as_uri()
data["botanical_scene"] = (BASE/"assets/themes/coastal/botanical_camellia.png").as_uri()
data["grocery_qr_placeholder"] = (BASE/"assets/common/qr_placeholder.svg").as_uri()

env = Environment(
    loader=FileSystemLoader(BASE / "templates"),
    autoescape=select_autoescape(["html"])
)

owners = SITE["owners"]
env.globals.update(owners=owners, owner_class=lambda owner:
                   "owner" + str(owners.index(owner)) if owner in owners else "shared")
template_name = "dashboard_rich.html"
try:
    html = env.get_template(template_name).render(**data)
except Exception:
    html = env.get_template("dashboard.html").render(**data)





# BEGIN PaperHome v0.9
from theme_manager import apply_theme
theme = apply_theme(data, now)
from typography import render_style
data["typeface"] = render_style()
from daily_weather import retain_daily_forecast
retain_daily_forecast(data, now)
from guest import stories
data["news"]=stories(now) if now.hour < 12 and not theme["night"] else []
data["short_date"]=now.strftime("%a, %b %-d").replace("Tue,", "Tues,")
from render_fingerprint import begin_render

# Use the same projected daylight boundary as the art, even for rainy scenes.
# Calendar rows retain their actual local times and recurring-event filters.
from editorial import portrait_context
data["edition"] = portrait_context(data, now, theme["night"])
from hourly_outlook import context as hourly_context
data.update(hourly_context(cached, now, theme["night"]))
data["editorial_serif"] = (BASE / "assets/fonts/sourceserif4.ttf").as_uri()


if data["edition"]["period"] == "evening":
    from evening_pair import attach
    from theme_manager import prefs
    attach(data,prefs()["evening_mode"])
    if not data.get("wide_edition"):
        data["news"]=stories(now)

candidate, fingerprint = begin_render(BASE, OUTPUT, env, data)
html = env.get_template("dashboard_themed.html").render(**data)
# END PaperHome v0.9

OUTPUT.mkdir(exist_ok=True)
html_tmp = OUTPUT / "dashboard.tmp.html"
html_tmp.write_text(html)

landscape_rendered = False
with sync_playwright() as p:
    browser = p.chromium.launch(
        executable_path=CHROMIUM,
        headless=True,
        args=["--disable-dev-shm-usage"]
    )

    try:
        page = browser.new_page(
            viewport={"width": WIDTH, "height": HEIGHT},
            device_scale_factor=1
        )
        page.goto(html_tmp.as_uri())
        page.wait_for_selector("html[data-layout=ready]", state="attached", timeout=15000)
        from main_profiles import apply_main_profile
        apply_main_profile(page)
        page.screenshot(
            path=str(OUTPUT / "render.tmp.png"),
            animations="disabled"
        )
        try:
            from layout_review import capture
            capture(page, OUTPUT/'render.tmp.png', 1, data['edition']['period'], OUTPUT)
        except Exception as exc:
            print("Review unavailable", type(exc).__name__, flush=True)
        page.close()
        try:
            from landscape import render_landscape
            render_landscape(browser, env, data, OUTPUT)
            landscape_rendered = True
        except Exception:
            # Keep the working portrait output even if the optional second display fails.
            import traceback
            print("Secondary display render failed; portrait remains enabled", flush=True)
            traceback.print_exc()
            raise

    finally:
        browser.close()

# Representative six-color e-paper palette.
# Actual physical colors will depend on the Samsung panel.
colors = [
    (0, 0, 0),
    (255, 255, 255),
    (255, 0, 0),
    (0, 128, 0),
    (0, 0, 255),
    (255, 255, 0)
]

palette = Image.new("P", (1, 1))
palette.putpalette(
    [channel for color in colors + [colors[0]] * 250
     for channel in color]
)

with Image.open(OUTPUT / "render.tmp.png") as source:
    final = source.convert("RGB").quantize(
        palette=palette,
        dither=Image.Dither.NONE
    )

    # Export standard RGB PNG for display compatibility.
    final.convert("RGB").save(
        OUTPUT / "display1.tmp.png",
        optimize=True
    )

    assert final.size == (WIDTH, HEIGHT)
    color_count = len(final.convert("RGB").getcolors(256))

(OUTPUT / "display1.tmp.png").replace(OUTPUT / "display1.png")
(OUTPUT / "render.tmp.png").replace(OUTPUT / "original.png")
html_tmp.replace(OUTPUT / "dashboard.html")

print(f"Rendered {WIDTH} x {HEIGHT}")
print(f"Unique colors: {color_count}")
print(f"Output: {OUTPUT / 'display1.png'}")
print(f"Size: {(OUTPUT / 'display1.png').stat().st_size / 1024:.1f} KB")

if candidate is not None and landscape_rendered:
    candidate.write_text(fingerprint)
