"""Coalesce guest changes under the same lock as scheduled dashboard renders."""
from runtime import CHROMIUM, SITE
from datetime import datetime
import fcntl
import hashlib
import json
import os
from pathlib import Path
import tempfile
import time
import traceback
from zoneinfo import ZoneInfo

BASE = Path(__file__).resolve().parents[1]
OUT = BASE / "output"
from runtime import SHOP_ACCESS as ACCESS
INTERVAL = 300


def stamp(path):
    try:
        return path.stat().st_mtime_ns
    except FileNotFoundError:
        return 0


def revision():
    # Only timestamps cross the service boundary. Never open the shop database.
    return [stamp(ACCESS.with_name("changed")), stamp(ACCESS), stamp(OUT / ".guest-request")]


def state():
    try:
        return json.loads((OUT / ".guest-state").read_text())
    except (FileNotFoundError, ValueError):
        return {}


def remaining(previous):
    # Existing PNGs cover upgrades and an interruption during publication.
    last = max(previous.get("published", 0),
               stamp(OUT / "display3.png") / 1e9, stamp(OUT / "display4.png") / 1e9)
    deadline = max(last + INTERVAL, previous.get("batch_due", 0))
    return max(0, deadline - time.time())


def starts_batch(previous, current):
    # Only the shopping marker starts a batch. Stay/config changes and
    # regular dashboard runs still respect any existing list deadline.
    return (current[0] and current[0] != previous.get("revision", [0])[0]
            and "batch_due" not in previous)


def save(previous):
    with tempfile.NamedTemporaryFile(mode="w", dir=OUT, delete=False) as tmp:
        json.dump(previous, tmp)
    os.replace(tmp.name, OUT / ".guest-state")


def prepare():
    from jinja2 import Environment, FileSystemLoader, select_autoescape
    from daily_weather import retain_daily_forecast
    from guest import guest_context
    from theme_manager import apply_theme
    from typography import render_style

    now = datetime.now(ZoneInfo(SITE["timezone"]))
    env = Environment(loader=FileSystemLoader(BASE/"templates"), autoescape=select_autoescape(["html"]))
    config = json.loads((BASE/"data/dashboard.json").read_text())
    cache = BASE/"data/private/ha_cache.json"
    live = json.loads(cache.read_text()) if cache.exists() else {}
    data = dict(location=config.get("location",SITE["location"]), weather=live.get("weather",config["weather"]),
                weekday=now.strftime("%A"), date_label=now.strftime("%B %-d, %Y"),
                updated=now.strftime("%-I:%M %p"), typeface=render_style())
    data["night"] = apply_theme(data, now)["night"]
    retain_daily_forecast(data, now)
    context = guest_context(env, data, now)
    from coastal_tides import guest_tides
    context['tides'] = guest_tides(BASE, now, context.get('stay'), live)
    if context["shopping"] and not context["shopping"]["available"]:
        raise RuntimeError("Guest list temporarily unavailable; keeping previous images")
    digest = hashlib.sha256()
    for template in ("guest.html", "guest_portrait.html"):
        stable = env.get_template(template).render(**{**context, "updated": ""})
        digest.update(stable.encode())
    return digest.hexdigest(), env, context


def publish(env, context):
    from guest import render_guest
    from playwright.sync_api import sync_playwright
    with sync_playwright() as engine:
        browser = engine.chromium.launch(executable_path=CHROMIUM,
                                         args=["--disable-dev-shm-usage"])
        try:
            render_guest(browser, env, context, OUT)
        finally:
            browser.close()


def refresh_locked(scheduled=False, *, force=False):
    """Caller holds output/.render.lock, including during the final rename."""
    if scheduled:
        (OUT / ".guest-request").touch()
    previous = state()
    # Take the revision BEFORE reading the list. Changes during rendering
    # remain pending for the next five-minute window.
    current = revision()
    if not force and current == previous.get("revision"):
        return
    if not force and starts_batch(previous, current):
        # Persist the first observed edit before waiting, even in a cooldown.
        previous["batch_due"] = current[0] / 1e9 + INTERVAL
        save(previous)
    delay = remaining(previous)
    if not force and not scheduled and not delay:
        from render_cooldown import remaining as cooldown
        delay = cooldown(OUT)
    if delay and not force:
        if scheduled:
            print(f"Guest images queued for the next render window ({delay:.0f}s).", flush=True)
        return
    from render_status import track
    with track(OUT,"guest"):
        perform(previous,current,force=force)


def perform(previous,current,*,force=False):
    digest, env, context = prepare()
    if force or previous.get("digest") != digest or not all(stamp(OUT/f"display{n}.png") for n in (3,4)):
        publish(env, context)
        previous.update(digest=digest, published=time.time())
        print(f"{datetime.now().isoformat(timespec='seconds')} Published guest displays 3 and 4.", flush=True)
    previous.pop("batch_due", None)
    previous["revision"] = current
    save(previous)


def service_queue():
    """Never wait for sync.lock with .render.lock held."""
    from render_cooldown import pending, remaining as cooldown
    import subprocess
    import sys

    previous = state()
    current = revision()
    if not pending(OUT).exists() and (current == previous.get("revision") or
            (not starts_batch(previous, current) and remaining(previous))):
        return
    with (BASE / "data/private/sync.lock").open("a") as sync:
        try:
            fcntl.flock(sync, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return
        if pending(OUT).exists():
            if not cooldown(OUT):
                subprocess.run([sys.executable, str(BASE / "app/render.py")],
                               cwd=BASE / "app", check=True, timeout=180,
                               pass_fds=(sync.fileno(),))
            return
        with (OUT / ".render.lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            refresh_locked()


def watch():
    OUT.mkdir(exist_ok=True)
    while True:
        try:
            service_queue()
        except Exception:
            traceback.print_exc()
            time.sleep(28)
        time.sleep(2)


if __name__ == "__main__":
    watch()
