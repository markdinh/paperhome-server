from datetime import datetime
from fastapi import Depends,HTTPException,Request
from fastapi.responses import JSONResponse
import solar_plan as sp
from settings import authenticate,router,save_settings,verify_csrf


def describe(p,now):
    current=sp.effective(p,now.date())
    future=[datetime.fromtimestamp(ms/1000,sp.TZ).strftime('%a %b %-d · %-I:%M %p')
            for ms in sp.plan(p,now) if ms>now.timestamp()*1000][:3]
    return JSONResponse({**current,'next':future},headers={'Cache-Control':'no-store'})


@router.get('/api/refresh-plan')
def read_plan(_=Depends(authenticate)):
    return describe(sp.config(),datetime.now(sp.TZ))


@router.post('/api/refresh-plan')
async def set_plan(request:Request,_=Depends(authenticate)):
    verify_csrf(request)
    try:
        p=sp.validate(await request.json())
    except ValueError as exc:
        raise HTTPException(400,str(exc))
    save_settings({'refresh_plan':p})
    return describe(p,datetime.now(sp.TZ))
