"""Locally maintained guest restaurant guide. No location-specific scraping."""
import base64
import io
import json
import os
import tempfile
from datetime import date

import qrcode
from daily_photo import cached
from fastapi import Depends, HTTPException, Request
from settings import BASE, authenticate, router, verify_csrf
from guest_shop import ACCESS, ORIGINS
from runtime import font_uri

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

def publish_guide():
    picks = read(CACHE/'favorites.json', [])
    guide = dict(picks=picks, extra=[])
    if guide != read(GUIDE, {}):
        write(GUIDE, guide, 0o640)
    return picks

def suite_extras(day):
    picks = publish_guide()
    url = (ORIGINS.get('public') or ORIGINS.get('local') or '').rstrip('/')
    buf = io.BytesIO()
    if url:
        qrcode.make(url+'/dining',border=4,box_size=6).save(buf,format='PNG')
    else:
        from PIL import Image
        Image.new('RGB',(240,240),'white').save(buf,format='PNG')
    return dict(photo=cached(date.fromisoformat(day)),dining=picks[:3],
                dining_qr='data:image/png;base64,'+base64.b64encode(buf.getvalue()).decode(),
                script_font=font_uri('allura'))

@router.get('/api/dining')
def dining(_=Depends(authenticate)):
    return read(CACHE/'favorites.json', [])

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
