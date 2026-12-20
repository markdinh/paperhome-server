"""Issue a scoped, date-limited shopping link without exposing dashboard data."""
from runtime import TZ

import base64
from datetime import datetime
import hashlib
from io import BytesIO
import json
import os
from pathlib import Path
import secrets
import tempfile
from zoneinfo import ZoneInfo

import httpx
import qrcode
from fastapi import Depends, HTTPException, Request
from fastapi.responses import JSONResponse

from settings import authenticate, load_settings, router, save_settings, verify_csrf

from runtime import SHOP_ACCESS as ACCESS
ORIGINS = {'local':os.getenv('PAPERHOME_SHOP_LOCAL_URL',''), 'public':os.getenv('PAPERHOME_SHOP_PUBLIC_URL','')}


def publish(guest, *, rotate=False, enabled=None, origin=None, save_guest=False):
    settings = load_settings()
    previous = settings.get('guest', {})
    state = settings.get('guest_shop', {}).copy()
    new_stay = not state or any(previous.get(k) != guest.get(k) for k in ('name','arrival'))
    if new_stay:
        state['stay'] = secrets.token_hex(16)
    if enabled is None:
        enabled = state.get('enabled',False)
    if new_stay or rotate or enabled != state.get('enabled'):
        state['key'] = secrets.token_urlsafe(24)
    state.update(enabled=enabled, origin=origin or state.get('origin','local'))
    if enabled and not ORIGINS.get(state['origin']):
        raise HTTPException(400, 'Configure the shopping URL before enabling sharing')
    ACCESS.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    access = dict(enabled=enabled and bool(guest.get('name')),stay=state['stay'],
                  arrival=guest.get('arrival',''),departure=guest.get('departure',''),
                  digest=hashlib.sha256(state['key'].encode()).hexdigest())
    # A setgid directory gives only the shopping account read access to this file.
    with tempfile.NamedTemporaryFile('w',dir=ACCESS.parent,delete=False) as f:
        json.dump(access,f)
        os.fchmod(f.fileno(),0o640)
    try:
        changes = {'guest_shop':state}
        if save_guest:
            changes['guest'] = guest
        save_settings(changes)
        os.replace(f.name,ACCESS)
    finally:
        Path(f.name).unlink(missing_ok=True)
    return state


def active_link(settings, today):
    guest = settings.get('guest',{})
    state = settings.get('guest_shop',{})
    if state.get('enabled') and guest.get('name') and guest['arrival'] <= today <= guest['departure']:
        if ORIGINS.get(state['origin']):
            return ORIGINS[state['origin']].rstrip('/') + '/#' + state['key']
    return ''


def display_list(today):
    """Read only the active guest list via the same scoped API as the phone."""
    settings = load_settings()
    url = active_link(settings,today)
    if not url:
        return None
    image = qrcode.make(url,box_size=6,border=4)
    out = BytesIO()
    image.save(out,format='PNG')
    result = dict(qr='data:image/png;base64,' + base64.b64encode(out.getvalue()).decode(),
                  available=False, entries=[], checked=0, remaining=0)
    try:
        response = httpx.get('http://127.0.0.1:8091/api/items', timeout=3, trust_env=False,
                             headers={'Authorization':'Bearer ' + settings['guest_shop']['key']})
        response.raise_for_status()
        rows = response.json()
        pending = [item['name'] for item in rows if not item['done']]
        result.update(available=True, entries=pending[:12], checked=len(rows)-len(pending),
                      remaining=max(0,len(pending)-12))
    except (httpx.HTTPError, ValueError, KeyError, TypeError):
        print('Guest shopping list unavailable at render time',flush=True)
    return result


@router.get('/api/guest-shop')
def info(_=Depends(authenticate)):
    settings = load_settings()
    state = settings.get('guest_shop',{})
    today = datetime.now(TZ).date().isoformat()
    return JSONResponse(dict(enabled=state.get('enabled',False),origin=state.get('origin','local'),
                             link=active_link(settings,today)),headers={'Cache-Control':'no-store'})


@router.post('/api/guest-shop')
async def configure(request:Request,_=Depends(authenticate)):
    verify_csrf(request)
    body = await request.json()
    if (not isinstance(body,dict) or type(body.get('enabled')) is not bool
            or type(body.get('rotate')) is not bool or body.get('origin') not in ('local','public')):
        raise HTTPException(400,'Check the shopping options.')
    publish(load_settings().get('guest',{}),**{k:body[k] for k in ('enabled','rotate','origin')})
    return info()


if __name__ == '__main__':
    publish(load_settings().get('guest',{}))
