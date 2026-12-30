from runtime import BASE
import json
import fcntl
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from settings import authenticate, verify_csrf, save_settings
from theme_manager import registry, prefs, validate_preferences, choose, asset_path, import_theme, archive_theme, MAX_ZIP, TZ
from starlette.concurrency import run_in_threadpool

router=APIRouter(prefix='/settings/appearance')
CACHE=BASE/'data/private/ha_cache.json'
LOCK=BASE/'data/private/sync.lock'

@contextmanager
def mutation_lock():
    with LOCK.open('a') as lock:
        try: fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError: raise HTTPException(409,'Sync or theme change running; retry shortly')
        yield


@router.get('/config')
def config(_=Depends(authenticate)):
    themes=registry(); p=prefs()
    from evening_pair import get
    credits=[]
    for wide in (False,True):
        photo=get(datetime.now(TZ).date(),wide)
        if photo:
            credits.append(dict(layout='Landscape' if wide else 'Portrait',credit=photo['credit'],
                caption=photo['caption'],source=photo['source']))
    try: weather=json.loads(CACHE.read_text()).get('weather',{})
    except (OSError,ValueError): weather={}
    from solar_plan import boundaries
    now=datetime.now(TZ)
    active=choose(p,themes,now,weather)
    rise,setting=boundaries(now.date())
    daylight=dict(sunrise=rise.strftime('%-I:%M %p'),sunset=setting.strftime('%-I:%M %p'))
    return JSONResponse({'preferences':p,'evening_credits':credits,'themes':list(themes.values()),'active':active,'daylight':daylight},headers={'Cache-Control':'no-store'})

@router.post('/config')
async def save(request:Request,_=Depends(authenticate)):
    verify_csrf(request)
    body=await request.json()
    with mutation_lock():
        if isinstance(body,dict) and body.get('daylight_mode')=='automatic':
            saved=prefs()
            for key in ('night_start','night_end'):
                body[key]=saved[key]
        try: p=validate_preferences(body,registry())
        except (ValueError,TypeError): raise HTTPException(400,'Invalid appearance preferences; select installed themes and valid times')
        save_settings({'appearance':p})
    return {'saved':True}

@router.get('/art/{theme}/{scene}')
def art(theme:str,scene:str,_=Depends(authenticate)):
    try: p=asset_path(theme,scene)
    except ValueError: raise HTTPException(404,'Artwork unavailable')
    return FileResponse(p,media_type='image/webp' if p.suffix=='.webp' else 'image/png',headers={'Cache-Control':'private, no-store','X-Content-Type-Options':'nosniff'})

async def read_zip(request):
    data=bytearray()
    async for chunk in request.stream():
        if len(data)+len(chunk)>MAX_ZIP: raise HTTPException(413,'Theme ZIP exceeds 32 MiB')
        data.extend(chunk)
    return bytes(data)

def install_zip(data, replace_id=None):
    with mutation_lock():
        try: return import_theme(data,replace_id)
        except ValueError as exc: raise HTTPException(400,str(exc))

@router.post('/import')
async def upload(request:Request,_=Depends(authenticate)):
    verify_csrf(request)
    m=await run_in_threadpool(install_zip,await read_zip(request))
    return {'installed':m['id']}

@router.post('/update/{theme}')
async def update(theme:str,request:Request,_=Depends(authenticate)):
    verify_csrf(request)
    m=await run_in_threadpool(install_zip,await read_zip(request),theme)
    return {'updated':m['id']}

@router.post('/delete/{theme}')
def delete(theme:str,request:Request,_=Depends(authenticate)):
    verify_csrf(request)
    with mutation_lock():
        themes=registry()
        if theme not in themes: raise HTTPException(404,'Theme not installed')
        if len(themes)<=1: raise HTTPException(400,'Cannot delete the last installed theme')
        p=prefs()
        remaining={k:v for k,v in themes.items() if k!=theme}
        p['enabled_themes']=[k for k in p['enabled_themes'] if k in remaining]
        if p['fixed_theme']==theme: p['fixed_theme']=next(iter(p['enabled_themes'] or remaining))
        if not p['enabled_themes']: p['enabled_themes']=[p['fixed_theme']]
        p=validate_preferences(p,remaining)
        archived=archive_theme(theme,'deleted')
        try: save_settings({'appearance':p})
        except Exception:
            archived.rename(archived.parent.parent/theme)
            raise
    return {'deleted':theme,'archive':archived.name}


@router.get('/typography')
def typography_config(_=Depends(authenticate)):
    import typography as typo
    return JSONResponse(dict(fonts=typo.FONTS, defaults=typo.DEFAULT,
                             ranges=typo.RANGES, values=typo.preferences()),
                        headers={'Cache-Control':'no-store'})


@router.post('/typography')
async def typography_save(request: Request, _=Depends(authenticate)):
    import subprocess
    import sys
    import typography as typo
    from settings import BASE
    verify_csrf(request)
    try:
        values = typo.validate(await request.json())
    except ValueError as error:
        raise HTTPException(400, str(error))
    with mutation_lock():
        save_settings({'typography': values})
        try:
            await run_in_threadpool(subprocess.run, [sys.executable, str(BASE/'app/render.py')],
                                    cwd=BASE/'app', timeout=180, check=True)
        except (subprocess.SubprocessError, OSError):
            raise HTTPException(500, 'Saved, but rendering failed. Check the server logs.')
        if not (BASE/'output/.render-fingerprint').is_file():
            raise HTTPException(500, 'Saved, but some displays did not render. Retry after checking the logs.')
    return {'saved': True}
