"""Guest dining guide and daily photograph, independent of guest identity.

Favorites are edited in Settings and stored in ``data/private/favorites.json``.
Installations can add more local listings without changing source code:

* ``data/private/dining-extra.json``: a static list of ``[name, location, phone, https-url]`` rows.
* ``data/private/dining_source.py``: an optional module defining ``nearby()`` that returns rows
  in the same format. It runs at most once a day and failures keep the cached list.
"""
import base64
import importlib.util
import io
import json
import os
import tempfile
import time
from datetime import date

import qrcode
from daily_photo import cached
from fastapi import Depends, HTTPException, Request
from settings import BASE, authenticate, router, verify_csrf
from guest_shop import ACCESS
from runtime import SITE, font_uri

CACHE = BASE/'data/private'
GUIDE = ACCESS.with_name('dining.json')


def read(path, default):
    try:
        return json.loads(path.read_text())
    except (ValueError, OSError):
        return default

def write(path, value, mode=0o600):
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    with tempfile.NamedTemporaryFile('w', dir=path.parent, delete=False) as f:
        json.dump(value, f)
        os.fchmod(f.fileno(), mode)
    os.replace(f.name, path)


def local_source():
    """Return the optional installation-specific ``nearby`` loader, or None."""
    path = CACHE/'dining_source.py'
    if not path.is_file():
        return None
    spec = importlib.util.spec_from_file_location('paperhome_dining_source', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return getattr(module, 'nearby', None)


def daily(day, key, loader):
    path=CACHE/(key+'.json')
    prev=read(path,{})
    if prev.get('day')!=day and time.time()-prev.get('attempt',0)>3600:
        try:
            prev=dict(day=day,value=loader())
        except Exception as exc:
            print('Keeping cached',key,type(exc).__name__,flush=True)
            prev['attempt']=time.time()
        write(path,prev)
    return prev.get('value')


def publish_guide():
    picks=read(CACHE/'favorites.json',[])
    extra=read(CACHE/'dining-extra.json',[])+read(CACHE/'coast-restaurants.json',{}).get('value',[])
    guide=dict(picks=picks,extra=extra)
    if guide!=read(GUIDE,{}):
        write(GUIDE,guide,0o640)
    return picks


def dining_qr():
    url=(SITE.get('public_shop') or SITE.get('local_shop') or '').rstrip('/')
    buf=io.BytesIO()
    if url:
        qrcode.make(url+'/dining',border=4,box_size=6).save(buf,format='PNG')
    else:
        from PIL import Image
        Image.new('RGB',(240,240),'white').save(buf,format='PNG')
    return 'data:image/png;base64,'+base64.b64encode(buf.getvalue()).decode()


def suite_extras(day):
    from evening_pair import get
    target = date.fromisoformat(day)
    pic = get(target, True) or cached(target)
    loader = local_source()
    if loader:
        daily(day,'coast-restaurants',loader)
    picks=publish_guide()
    return dict(photo=pic,dining=picks[:3],dining_qr=dining_qr(),script_font=font_uri('allura'))


@router.get('/api/dining')
def dining(_=Depends(authenticate)):
    return read(CACHE/'favorites.json',[])


@router.post('/api/dining')
async def save_dining(request: Request,_=Depends(authenticate)):
    verify_csrf(request)
    rows=await request.json()
    if not isinstance(rows,list) or len(rows)>25:
        raise HTTPException(400,'Enter up to 25 places.')
    for row in rows:
        if (not isinstance(row,list) or len(row)!=4 or
            any(not isinstance(v,str) or len(v)>n or '|' in v or '\n' in v for v,n in zip(row,[60,90,30,250]))
            or not row[0].strip() or not row[1].strip() or (row[3] and not row[3].startswith('https://'))):
            raise HTTPException(400,'Each row needs a name, location, optional phone and optional HTTPS website.')
    write(CACHE/'favorites.json',rows)
    publish_guide()
    (BASE/'output/.guest-request').touch()
    return rows
