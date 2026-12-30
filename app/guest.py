"""Guest displays share the household render clock, but receive no calendar data."""
from runtime import BASE

import base64
from runtime import font_uri
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from email.utils import parsedate_to_datetime
import json
import os
from pathlib import Path
import tempfile
import xml.etree.ElementTree as ET

import httpx
from fastapi import Depends, HTTPException, Request
from runtime import SITE
import guest_shop
from settings import BASE, authenticate, load_settings, save_settings, verify_csrf, router

PRIVATE = BASE / "data/private"
# Local feeds come from the installation config ("local_feeds": {"Label": "https://..."}),
# or from PAPERHOME_LOCAL_RSS. National feeds are general-purpose public sources.
LOCAL_FEEDS = SITE.get("local_feeds") or {"Local news": os.getenv("PAPERHOME_LOCAL_RSS", "")}
FEEDS = {
    **LOCAL_FEEDS,
    "NPR": "https://feeds.npr.org/1003/rss.xml",
    "CBS News": "https://www.cbsnews.com/latest/rss/us",
}
DEFAULT = dict(artwork="home", name="", arrival="", departure="", scene="Coastal cliffs",
               local="Off", national="Off", local_count="4", national_count="4")
# Installations can change defaults for unsaved settings, e.g. {"local": "<feed label>", "national": "NPR"}.
DEFAULT.update({k: str(v) for k, v in (SITE.get("guest_defaults") or {}).items() if k in DEFAULT})
OPTIONS = dict(artwork=("home", "coast"), scene=("Coastal cliffs", "Headland", "Beach"),
               local=(*LOCAL_FEEDS, "Off"), national=("NPR", "CBS News", "Off"),
               local_count=tuple("12345"), national_count=tuple("12345"))


def validate(values):
    if not isinstance(values, dict) or any(not isinstance(values.get(k), str) for k in DEFAULT):
        raise ValueError("Check the guest settings.")
    result = {k: values[k].strip() for k in DEFAULT}
    if len(result["name"]) > 32 or any(result[k] not in opts for k, opts in OPTIONS.items()):
        raise ValueError("Check the guest name and display options.")
    if any(result[k] for k in ("name", "arrival", "departure")):
        if not all(result[k] for k in ("name", "arrival", "departure")):
            raise ValueError("Enter a name and both dates, or clear all three.")
        if date.fromisoformat(result["departure"]) < date.fromisoformat(result["arrival"]):
            raise ValueError("Departure must be on or after arrival.")
    return result


def current_preferences():
    saved = load_settings().get("guest", {}).copy()
    if "count" in saved:
        saved["local_count"] = saved["national_count"] = saved.pop("count")
    # Installations may map scene names saved by earlier versions to the current ones.
    aliases = SITE.get("scene_aliases") or {}
    if saved.get("scene") in aliases:
        saved["scene"] = aliases[saved["scene"]]
    return {**DEFAULT, **saved}


@router.get("/api/guest")
def guest_settings(_=Depends(authenticate)):
    return current_preferences()


@router.post("/api/guest")
async def save_guest(request: Request, _=Depends(authenticate)):
    verify_csrf(request)
    try:
        config = validate(await request.json())
    except ValueError as error:
        raise HTTPException(400, str(error))
    guest_shop.publish(config,save_guest=True)
    return config


FEED_LIMIT = 2_000_000


def fetch_feed(url, limit=FEED_LIMIT, hops=3):
    """Fetch a feed: at most ``limit`` bytes, redirects only within the same host."""
    start = httpx.URL(url)
    with httpx.Client(timeout=5, follow_redirects=False) as client:
        for _ in range(hops + 1):
            with client.stream("GET", url) as response:
                if response.is_redirect:
                    url = response.next_request.url if response.next_request else None
                    if url is None or url.host != start.host or url.scheme not in ("https", start.scheme):
                        raise httpx.HTTPError("Feed redirected to another host")
                    continue
                response.raise_for_status()
                body = bytearray()
                for chunk in response.iter_bytes():
                    body += chunk
                    if len(body) > limit:
                        raise httpx.HTTPError("Feed too large")
                return bytes(body)
    raise httpx.HTTPError("Too many feed redirects")


def headlines(source, now):
    path = PRIVATE / (source.replace(" ", "-") + ".json")
    try:
        cached = json.loads(path.read_text())
        age = now.timestamp() - cached["time"]
    except (OSError, ValueError, KeyError, TypeError):
        age = float("inf")
    if 0 <= age < 1800 and cached.get("limit") == 5:
        return cached["items"]
    try:
        items = []
        for item in ET.fromstring(fetch_feed(FEEDS[source])).iter("item"):
            title = " ".join((item.findtext("title") or "").split())
            try:
                published = parsedate_to_datetime(item.findtext("pubDate") or "")
                if now - published > timedelta(hours=36):
                    continue
            except (ValueError, TypeError):
                continue
            if title and title not in items:
                items.append(title)
            if len(items) == 5:
                break
        if items:
            path.write_text(json.dumps(dict(time=now.timestamp(), items=items, limit=5)))
            return items
    except (httpx.HTTPError, httpx.InvalidURL, ET.ParseError, OSError):
        pass
    return cached["items"] if 0 <= age < 21600 else []


def coast(env, scene):
    svg = env.get_template("coast.svg").render(scene=scene)
    return "data:image/svg+xml;base64," + base64.b64encode(svg.encode()).decode()


def stories(now):
    cfg = current_preferences()
    sources = [(region,cfg[k],int(cfg[k+"_count"])) for region,k in ((SITE.get("local_region_label") or "Local","local"),("National","national"))
               if cfg[k] != "Off" and FEEDS.get(cfg[k])]
    with ThreadPoolExecutor(max_workers=2) as pool:
        news = [(region,source,items[:limit])
                for (region,source,limit),items in zip(sources,pool.map(lambda s: headlines(s[1],now),sources))]
    return [dict(region=region, title=items[i]) for i in range(5)
            for region, source, items in news if i < len(items)]


def portrait_details(cfg, now, night, weather):
    today = now.date()
    period = "night" if night else "am" if now.hour < 12 else "pm"
    start = today - timedelta(days=(today.weekday() + 1) % 7)
    stay = None
    if cfg["name"] and cfg["arrival"] <= today.isoformat() <= cfg["departure"]:
        arrival = date.fromisoformat(cfg["arrival"])
        departure = date.fromisoformat(cfg["departure"])
        stay = dict(arrival=arrival, departure=departure, nights=(departure-arrival).days)
    forecast = weather.get("forecast") or []
    week = [dict(day="Today", high=weather.get("high"), low=weather.get("low"),
                 icon=weather.get("icon","cloud"))]
    tomorrow = None
    for offset in range(1, 7):
        target = today + timedelta(days=offset)
        match = next((f for f in forecast if f.get("date") == target.isoformat()
                      or (not f.get("date") and f.get("day") == target.strftime("%a"))), None)
        if match:
            week.append(match)
            if offset == 1:
                tomorrow = match
    return dict(mode=period, today=today, stay=stay, week=week, tomorrow=tomorrow,
                dates=[start + timedelta(days=i) for i in range(28)],
                serif=font_uri("sourceserif4"))


def guest_context(env, data, now):
    from coast_feed import suite_extras
    cfg=current_preferences()
    today=now.date().isoformat()
    name=cfg["name"] if cfg["arrival"]<=today<=cfg["departure"] else ""
    news=stories(now)
    # Use the already selected artwork, including rotation and weather, without
    # passing any household calendar or grocery data into the guest template.
    home = cfg["artwork"] == "home"
    family = data["premium_family"] if home else ""
    portrait = portrait_details(cfg, now, data["night"], data["weather"])
    extras = suite_extras(today)
    if portrait["mode"] == "night":
        from editorial import evening_photo
        portrait["picture"] = evening_photo(now.date(), paired=True)
    result = dict(**portrait, **extras,short_date=now.strftime("%a, %b %-d").replace("Tue,", "Tues,"),name=name, suite_place=SITE.get("suite_place") or SITE["location"], scene=SITE["location"] if home else cfg["scene"],
                art=data["vintage_hero"] if home else coast(env, cfg["scene"]),
                family=family, active_scene=data.get("active_scene"), typeface=data["typeface"],
                accent=data["theme_accent"] if home else "#9d402a",
                today_icon=data["vintage_icon"], news=news,
                shopping=guest_shop.display_list(today),
                suite=json.loads((PRIVATE/"suite.json").read_text()),
                qr="data:image/png;base64," + base64.b64encode((PRIVATE/"suite.png").read_bytes()).decode(),
                weather=data["weather"], weekday=data["weekday"], date_label=data["date_label"],
                updated=data["updated"])
    return result


def render_guest(browser, env, guest, output, portrait_only=False):
    with tempfile.TemporaryDirectory(dir=output) as tmp:
        # Render from a private file so Chromium can load the local font files.
        html = Path(tmp) / "guest.html"
        for number, width, height in [(3,2560,1440),(4,1440,2560)]:
            if portrait_only and number == 3:
                continue
            template = "guest_portrait.html" if number == 4 else "guest.html"
            html.write_text(env.get_template(template).render(**guest))
            page = browser.new_page(viewport=dict(width=width,height=height))
            try:
                page.goto(html.as_uri())
                page.wait_for_selector("html[data-layout=ready]", state="attached", timeout=15000)
                if not page.evaluate("Array.from(document.images).every(i=>i.naturalWidth>0)"):
                    raise ValueError("Guest artwork unavailable")
                if guest.get("mode")=="night" and guest.get("picture" if number==4 else "photo"):
                    from main_profiles import apply_main_profile
                    apply_main_profile(page)
                page.screenshot(path=str(Path(tmp)/f"display{number}.png"))
                try:
                    from layout_review import capture
                    capture(page, Path(tmp)/f"display{number}.png", number, guest["mode"], output)
                except Exception as exc:
                    print("Review unavailable", type(exc).__name__, flush=True)
            finally:
                page.close()
        for image in Path(tmp).glob("*.png"):
            image.chmod(0o600)
            os.replace(image,output/image.name)


@router.get("/api/coast")
def preview_coast(scene: str, _=Depends(authenticate)):
    from fastapi.responses import Response
    from jinja2 import Environment, FileSystemLoader
    if scene not in OPTIONS["scene"]:
        raise HTTPException(400, "Unknown artwork")
    env = Environment(loader=FileSystemLoader(BASE / "templates"))
    return Response(env.get_template("coast.svg").render(scene=scene), media_type="image/svg+xml")
