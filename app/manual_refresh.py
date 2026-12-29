"""Single-worker display refresh queue. No device access to admin credentials."""
import sys
from runtime import SITE
from urllib.parse import urlsplit
import fcntl
import os
import logging
import secrets
import subprocess
import threading
import time

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import JSONResponse
from settings import BASE, authenticate, load_settings, save_settings, verify_csrf

router = APIRouter()
DASHBOARD_HOST = urlsplit(SITE["dashboard"]).netloc
DISPLAY = SITE['display']
SECOND_DISPLAY = SITE.get('second_display')
DISPLAYS = tuple(ip for ip in (DISPLAY, SECOND_DISPLAY) if ip)
DEFAULT = dict(enabled=False, wait=60, interval=60)
guard = threading.Lock()
challenges = {ip: secrets.token_urlsafe(24) for ip in DISPLAYS}
started = float('-inf')
status = 'idle'


def config():
    # Unless saved otherwise, manual refresh is on only when a display address is configured.
    return {**DEFAULT, 'enabled': bool(DISPLAYS), **load_settings().get('manual_refresh', {})}


@router.get('/settings/api/manual-refresh')
def preferences(_=Depends(authenticate)):
    return config()


@router.post('/settings/api/manual-refresh')
async def configure(request: Request, _=Depends(authenticate)):
    verify_csrf(request)
    p = await request.json()
    if (not isinstance(p, dict) or type(p.get('enabled')) is not bool or
            type(p.get('wait')) is not int or not 15 <= p['wait'] <= 90 or
            type(p.get('interval')) is not int or not 30 <= p['interval'] <= 600):
        raise HTTPException(400, 'Check the manual wake settings.')
    save_settings({'manual_refresh': {key: p[key] for key in DEFAULT}})
    return config()


def event(*parts):
    print(time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime()),'MANUAL REFRESH',*parts,flush=True)


def sync():
    # Use the same lock and same data sources as the scheduled pipeline.
    with (BASE/'data/private/sync.lock').open('a') as lock:
        # Check again after waiting for any scheduled or guest job.
        fcntl.flock(lock, fcntl.LOCK_EX)
        from render_cooldown import remaining
        from datetime import datetime
        from efficiency import guest_panel, noon_ready, TZ
        prefs = load_settings()
        include_guest = guest_panel(prefs)
        if noon_ready(BASE, prefs, datetime.now(TZ)):
            event('reused verified noon preparation')
            return 'reused'
        numbers = (1,2,3,4) if include_guest else (1,2)
        delay = remaining(BASE/'output', config()['interval'], numbers)
        if delay:
            event('reused recent publication', 'remainingSeconds', round(delay, 1))
            return 'reused'
        images = [BASE/'output'/f'display{n}.png' for n in numbers]
        before = {p: p.stat().st_mtime_ns if p.exists() else None for p in images}
        for script in ('ha_sync.py', 'calendar_sync.py', 'render.py'):
            began=time.monotonic()
            event(script,"started")
            result = subprocess.run([sys.executable, str(BASE/'app'/script)],
                                    env={**os.environ, "PAPERHOME_MANUAL_RENDER": "1",
                                         "PAPERHOME_TRIGGER": "manual",
                                         "PAPERHOME_MAIN_ONLY": "0" if include_guest else "1"} if script == "render.py" else None,
                                    cwd=BASE/'app', timeout=180, pass_fds=(lock.fileno(),),
                                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            event(script, 'exit', result.returncode, 'elapsedMs', round((time.monotonic()-began)*1000))
            if result.returncode:
                logging.warning('Manual refresh failed in %s', script)
                if script == 'render.py':
                    return 'failed'
        stale = [p.name for p in images if not p.is_file() or p.stat().st_mtime_ns == before[p]]
        if stale:
            event("not updated", *stale)
            return "failed"
        event("published", *(p.name for p in images))
    return 'ready'


def worker():
    global status, started
    try:
        result = sync()
    except Exception:
        logging.exception('Manual sync failed')
        result = 'failed'
    with guard:
        event(result, 'elapsedMs', round((time.monotonic()-started)*1000))
        if result == 'reused':
            # A cache hit must not extend the publication's cooldown.
            started = float('-inf')
            status = 'ready'
        else:
            status = result


def display_only(request: Request):
    if request.client.host not in DISPLAYS or request.headers.get('host') != DASHBOARD_HOST:
        raise HTTPException(403)


def reply(p, ip):
    return JSONResponse(dict(state=status, wait=p['wait'], enabled=p['enabled'], token=challenges[ip]),
                        headers={'Cache-Control':'no-store'})


@router.get('/display/manual', dependencies=[Depends(display_only)])
def poll(request: Request):
    with guard:
        return reply(config(), request.client.host)


@router.post('/display/manual', dependencies=[Depends(display_only)])
async def start(request: Request):
    global status, started
    ip = request.client.host
    if request.headers.get('content-length') != '32':
        raise HTTPException(400)
    token = await request.body()
    p = config()
    with guard:
        if not secrets.compare_digest(token,challenges[ip].encode()):
            raise HTTPException(403)
        if p['enabled'] and status!='running' and time.monotonic()-started>=p['interval']:
            challenges[ip] = secrets.token_urlsafe(24)
            started = time.monotonic()
            status = 'running'
            event('accepted', 'wait', p['wait'], 'interval', p['interval'])
            threading.Thread(target=worker,daemon=True).start()
        else:
            event('joined' if status=='running' else 'rate limited' if p['enabled'] else 'disabled')
        return reply(p, ip)
