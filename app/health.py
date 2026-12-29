"""Read-only resource snapshot for the authenticated System tab."""
from runtime import SITE
import os
from pathlib import Path
import shutil
import subprocess
from datetime import datetime
from zoneinfo import ZoneInfo
from fastapi import Depends
from settings import BASE, authenticate, router

UNITS = ['paperhome','paperhome-shop','paperhome-guest-refresh','paperhome-tizen','paperhome-sync.timer']


@router.get('/api/resources')
def resources(_=Depends(authenticate)):
    try:
        result=subprocess.run(['systemctl','is-active',*UNITS],capture_output=True,text=True,timeout=4)
        states=dict(zip(UNITS,result.stdout.splitlines()))
    except (OSError, subprocess.TimeoutExpired):
        states={}
    with open('/proc/meminfo') as f:
        mem={line.split(':')[0]:int(line.split()[1])//1024 for line in f}
    disk=shutil.disk_usage(BASE)
    pct=100*disk.used/(disk.used+disk.free)
    warnings=['Disk usage exceeds 80%.'] if pct>80 else []
    renders={}
    for role,nums in [('Home',[1,2]),('Guest',[3,4])]:
        files=[BASE/f'output/display{i}.png' for i in nums]
        if all(f.exists() for f in files):
            stamp=min(f.stat().st_mtime for f in files)
            renders[role]=datetime.fromtimestamp(stamp,ZoneInfo(SITE["timezone"])).strftime('%b %-d, %-I:%M %p')
        else:
            warnings.append(role+' images missing.')
        count=BASE/'output'/('.failures-'+role.lower())
        if count.exists() and int(count.read_text() or 0)>=2:
            warnings.append(role+' rendering failed at least twice in a row.')
    for unit in UNITS:
        if states.get(unit)!='active':
            warnings.append(unit+' is not active.')
    return dict(cpu=f'{os.getloadavg()[0]:.2f} one-minute load · {len(os.sched_getaffinity(0))} cores',
                ram=f"{mem['MemTotal']-mem['MemAvailable']} of {mem['MemTotal']} MB used",
                disk=f'{pct:.0f}% used · {disk.free/2**30:.1f} GB free',services=states,
                renders=renders,warnings=warnings)


@router.get('/monitor', include_in_schema=False)
def display_monitor(panel: int = 0, days: int = 7, _=Depends(authenticate)):
    from fastapi.responses import HTMLResponse
    from jinja2 import Environment, FileSystemLoader
    from fastapi import HTTPException
    from manual_refresh import DISPLAYS
    from display_monitor import snapshot

    detail=bool(panel)
    panel=panel or 1
    if not 1 <= panel <= len(DISPLAYS):
        raise HTTPException(404, "Unknown display")
    ip = DISPLAYS[panel - 1]
    from monitor_overview import summarize, overview
    from server import layout_response
    from settings import load_settings
    days=14 if days==14 else 7
    layouts=layout_response(load_settings())['panels']
    reports=[snapshot(Path('/var/log/paperhome')/f'tizen-diagnostics-{addr}.log') for addr in DISPLAYS]
    cards=[summarize(report,BASE,p,p['name'],days) for report,p in zip(reports,layouts)]
    stats=overview(BASE,reports[0]['now'])
    try:
        system=resources(_)
    except (OSError,subprocess.SubprocessError):
        system=None

    env = Environment(loader=FileSystemLoader(BASE/'templates'), autoescape=True)
    try:
        page = env.get_template('monitor.html').render(
            panel=panel, panels=DISPLAYS, ip=ip, detail=detail, cards=cards, days=days, stats=stats, system=system, **reports[panel-1])
    except OSError:
        page = 'Display logs unavailable. Please try again later.'
        return HTMLResponse(page, status_code=503, headers={'Cache-Control':'no-store'})
    return HTMLResponse(page, headers={'Cache-Control':'private, no-store',
        'Referrer-Policy':'no-referrer','X-Content-Type-Options':'nosniff',
        'Content-Security-Policy':"default-src 'none'; style-src 'unsafe-inline'; img-src 'self'; frame-ancestors 'none'; base-uri 'none'"})
