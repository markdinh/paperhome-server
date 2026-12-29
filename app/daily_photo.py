"""Wikimedia Commons daily photo cache. Network work runs outside display renders."""
from runtime import BASE, TZ, WIKIMEDIA_USER_AGENT

import base64
from datetime import datetime, timedelta
import html
import io
import json
import os
from pathlib import Path
import re
import tempfile
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

import httpx
from PIL import Image, ImageOps

CACHE = BASE/"data/private/commons-days"
API = "https://commons.wikimedia.org/w/api.php"
HEADERS = {"User-Agent": WIKIMEDIA_USER_AGENT or "PaperHome/2.5"}


def plain(value):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", "", value)).split())


def rendition(info):
    # Never follow an original URL, even for images smaller than our target.
    url = info.get("thumburl", "")
    parts = urlsplit(url)
    if (parts.scheme != "https" or parts.netloc not in ("thumb.wikimedia.org", "upload.wikimedia.org")
            or not parts.path.startswith("/wikipedia/commons/thumb/")
            or parts.path == urlsplit(info["url"]).path
            or info["thumbwidth"] >= info["width"]
            or info["thumbwidth"] * info["thumbheight"] > 13000000):
        raise ValueError("No suitable non-original rendition")
    return url


def encode(image):
    buf = io.BytesIO()
    image.save(buf, "JPEG", quality=95, subsampling=0)
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()


def variants(raw):
    with Image.open(io.BytesIO(raw), formats=["JPEG", "PNG", "WEBP"]) as source:
        if source.width * source.height > 13000000:
            raise ValueError("Photo exceeds pixel budget")
        ImageOps.exif_transpose(source, in_place=True)
        pic = source.convert("RGB")
    pic = pic.point([round(255*(i/255)**0.77) for i in range(256)]*3)
    portrait = None
    if pic.width >= 480 and pic.height >= 700 and pic.width / pic.height <= 1.8:
        # Match the approved CSS cover crop. Save a display-sized image only.
        crop = ImageOps.fit(pic, (1440, 2560), method=Image.Resampling.LANCZOS,
                            centering=(0.35, 0.47))
        portrait = encode(crop)
    pic.thumbnail((1920, 1440), Image.Resampling.LANCZOS)
    return dict(image=encode(pic), portrait=portrait)


def download(day):
    with httpx.Client(headers=HEADERS, timeout=10, follow_redirects=False) as client:
        def api(**args):
            reply = client.get(API, params=dict(format="json", formatversion=2, **args))
            reply.raise_for_status()
            return reply.json()

        template = "Potd/" + day.isoformat()
        name = api(action="expandtemplates", text="{{"+template+"}}",
                   prop="wikitext")["expandtemplates"]["wikitext"].strip()
        if not name or "|" in name or "{" in name:
            raise ValueError("Photo not yet listed")
        def info(width):
            result = api(action="query", titles="File:"+name, prop="imageinfo",
                         iiprop="url|size|extmetadata", iiurlwidth=width,
                         iiextmetadatafilter="LicenseShortName|Artist")
            return result["query"]["pages"][0]["imageinfo"][0]

        item = info(3840)
        metadata = item["extmetadata"]
        author = plain(metadata["Artist"]["value"])
        license_name = plain(metadata["LicenseShortName"]["value"])
        if not author or len(author)>100 or not re.fullmatch(
                r"CC (BY|BY-SA) [234]\.0|CC0( 1.0)?", license_name):
            raise ValueError("Unsupported attribution")
        caption = api(action="parse", text="{{"+template+" (en)}}",
                      contentmodel="wikitext", prop="text")["parse"]["text"]
        caption = plain(re.sub(r"<!--.*?-->", "", caption, flags=re.S))
        if not caption or "Template:Potd/" in caption:
            caption = name.rsplit(".", 1)[0]
        for width in (3840, 1920, 1280, 960):
            if width >= item["width"] or width * item["height"] / item["width"] > 3600:
                continue
            try:
                variant = item if width == 3840 else info(width)
                url = rendition(variant)
                raw = bytearray()
                with client.stream("GET", url) as response:
                    response.raise_for_status()
                    if response.status_code != 200:
                        raise ValueError("Unexpected thumbnail response")
                    for chunk in response.iter_bytes(65536):
                        raw.extend(chunk)
                        if len(raw) > 12000000:
                            raise ValueError("Rendition exceeds byte budget")
                return dict(day=day.isoformat(), caption=caption, credit=author+" · "+license_name,
                            source=item["descriptionurl"], width=variant["thumbwidth"],
                            height=variant["thumbheight"], **variants(raw))
            except (httpx.HTTPError, ValueError, OSError):
                continue
        raise ValueError("No usable Wikimedia thumbnail")


def read_day(day, directory, verify=False):
    try:
        entry = json.loads((directory / (day.isoformat()+".json")).read_text())
        if entry["day"] != day.isoformat() or not entry["credit"] or not entry["image"]:
            return None
        if verify:
            for field in ("image", "portrait"):
                if field == "portrait" and entry[field] is None:
                    continue
                raw = base64.b64decode(entry[field].split(",",1)[1], validate=True)
                with Image.open(io.BytesIO(raw), formats=["JPEG"]) as image:
                    image.load()
        return entry
    except (OSError, ValueError, KeyError, IndexError, TypeError, AttributeError):
        return None


def cached(today, portrait=False, directory=CACHE):
    for day in (today, today-timedelta(days=1)):
        entry = read_day(day, directory)
        if entry:
            image = entry.pop("portrait", None)
            if portrait:
                if not image:
                    return None
                entry["image"] = image
            return entry
    return None


def refresh(today, directory=CACHE):
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    days = [today, today+timedelta(days=1), today-timedelta(days=1)]
    for day in days:
        if read_day(day, directory, verify=True):
            continue
        try:
            entry = download(day)
            with tempfile.NamedTemporaryFile("w", dir=directory, delete=False) as tmp:
                json.dump(entry, tmp)
            os.replace(tmp.name, directory/(day.isoformat()+".json"))
            print("Cached", day, entry["width"], entry["height"], flush=True)
        except (httpx.HTTPError, OSError, ValueError, KeyError, IndexError, TypeError) as exc:
            print("Photo retry next hour", day, type(exc).__name__, str(exc)[:140], flush=True)
    for path in directory.glob("????-??-??.json"):
        if path.stem not in {d.isoformat() for d in days}:
            path.unlink()


if __name__ == "__main__":
    if not WIKIMEDIA_USER_AGENT:
        raise SystemExit("Configure wikimedia_user_agent (or PAPERHOME_WIKIMEDIA_USER_AGENT) with your contact before fetching photos.")
    refresh(datetime.now(TZ).date())
    from evening_pair import prepare
    prepare(datetime.now(TZ).date())
