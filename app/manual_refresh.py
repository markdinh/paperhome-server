from runtime import BASE
import sys
"""Single-worker display refresh queue. No device access to admin credentials."""
import fcntl
import logging
import secrets
import subprocess
import threading
import time

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import JSONResponse
from settings import BASE, authenticate, load_settings, save_settings, verify_csrf

router = APIRouter()
from runtime import display_ip_allowed
DEFAULT = dict(enabled=False, wait=60, interval=60)
guard = threading.Lock()
challenge = secrets.token_urlsafe(24)
started = float('-inf')
status = 'idle'


def config():
    return {**DEFAULT, **load_settings().get('manual_refresh', {})}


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
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            # Join the in-progress refresh instead of launching a second browser.
            fcntl.flock(lock, fcntl.LOCK_EX)
            return 'joined'
        for script in ('ha_sync.py', 'calendar_sync.py', 'render.py'):
            began=time.monotonic()
            event(script,"started")
            result = subprocess.run([sys.executable, str(BASE/'app'/script)],
                                    cwd=BASE/'app', timeout=180, pass_fds=(lock.fileno(),),
                                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            event(script, 'exit', result.returncode, 'elapsedMs', round((time.monotonic()-began)*1000))
            if result.returncode:
                logging.warning('Manual refresh failed in %s', script)
                if script == 'render.py':
                    return 'failed'
    return 'ready'


def worker():
    global status
    try:
        result = sync()
        if load_settings().get('display_layout','').startswith('guest') and result!='failed':
            import guest_refresh as g
            # A pending list batch may outlast the device wait limit.
            until = time.monotonic()+90
            while g.state().get('revision') != g.revision():
                if time.monotonic() >= until:
                    result='deferred'
                    break
                time.sleep(1)
    except Exception:
        logging.exception('Manual sync failed')
        result = 'failed'
    with guard:
        status = result
        event(result, 'elapsedMs', round((time.monotonic()-started)*1000))


def display_only(request: Request):
    if not display_ip_allowed(request):
        raise HTTPException(403)


def reply(p):
    return JSONResponse(dict(state=status, wait=p['wait'], enabled=p['enabled'], token=challenge),
                        headers={'Cache-Control':'no-store'})


@router.get('/display/manual', dependencies=[Depends(display_only)])
def poll():
    with guard:
        return reply(config())


@router.post('/display/manual', dependencies=[Depends(display_only)])
async def start(request: Request):
    global status, started, challenge
    if request.headers.get('content-length') != '32':
        raise HTTPException(400)
    token = await request.body()
    p = config()
    with guard:
        if not secrets.compare_digest(token,challenge.encode()):
            raise HTTPException(403)
        if p['enabled'] and status!='running' and time.monotonic()-started>=p['interval']:
            challenge = secrets.token_urlsafe(24)
            started = time.monotonic()
            status = 'running'
            event('accepted', 'wait', p['wait'], 'interval', p['interval'])
            threading.Thread(target=worker,daemon=True).start()
        else:
            event('joined' if status=='running' else 'rate limited' if p['enabled'] else 'disabled')
        return reply(p)
