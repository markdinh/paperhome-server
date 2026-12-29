"""Server-only refresh policy. The panels still receive the original wake plan."""
from datetime import datetime
from pathlib import Path
import json
import os
import subprocess
import sys
import tempfile

from solar_plan import TZ, LEAD, DEFAULT, targets, effective

BASE = Path(__file__).resolve().parents[1]
CACHE_HOURS = (3, 10, 15, 21)
MARKER = '.noon-ready'


def job(now, plan):
    """The hourly timer owns :00. Existing solar cron handles all other minutes."""
    hour = now.replace(minute=0, second=0, microsecond=0)
    if now.minute >= 10:  # persistent timer catch-up must not replay a missed slot
        return 'cache'
    target = hour + LEAD
    if hour.hour == 12:
        return 'noon'
    if target in targets(plan, target.date()):
        return 'scheduled'
    if hour.hour in CACHE_HOURS:
        return 'cache'
    return 'idle'


def guest_panel(prefs):
    return any(str(prefs.get(k,'')).startswith('guest-')
               for k in ('display_layout','second_display_layout'))


def guest_due(prefs, day):
    stay = prefs.get('guest') or {}
    return guest_panel(prefs) or bool(stay.get('name') and
        stay.get('arrival','') <= day.isoformat() <= stay.get('departure',''))


def source_warnings(base, now, max_age=12*3600):
    """Report failed or overdue sources without exposing configuration or list contents."""
    warnings = []
    def old(value):
        try:
            age = now.timestamp() - datetime.fromisoformat(value).timestamp()
            return not -60 <= age <= max_age
        except (ValueError,TypeError):
            return True
    for name in ('ha','calendar'):
        try:
            obj = json.loads((base/'data/private'/(name+'_cache.json')).read_text())
            errors = obj.get('errors') or {}
            if name == 'calendar':
                if errors or old(obj.get('last_success')):
                    warnings.append('Calendar sync is stale or incomplete.')
            else:
                if 'weather' in errors or old(obj.get('weather_updated')):
                    warnings.append('Weather may be outdated.')
                if (any(key.startswith('todo.') for key in errors) or
                    any(old(entry.get('updated')) for entry in obj.get('grocery_lists',{}).values())):
                    warnings.append('Shopping list may be outdated. Check the Home Assistant connection.')
        except (OSError, ValueError, AttributeError, TypeError):
            warnings.append(('Home Assistant' if name=='ha' else 'Calendar')+' cache unavailable.')
    return warnings


def image_stamps(base):
    return [(base/'output'/f'display{n}.png').stat().st_mtime_ns for n in (1,2)]


def cache_stamps(base):
    return [(base/'data/private'/name).stat().st_mtime_ns
            for name in ('calendar_cache.json','ha_cache.json')]


def noon_ready(base, prefs, now):
    # Both panel maintenance launches look like manual wakes to v0.4.18.
    if now.hour != 12 or not 10 <= now.minute < 19 or guest_panel(prefs):
        return False
    out = base/'output'
    try:
        state = json.loads((out/MARKER).read_text())
        return (state['date'] == now.date().isoformat()
                and state['sources'] == cache_stamps(base)
                and state['images'] == image_stamps(base)
                and not (out/'.render-pending').exists()
                and not (out/'.failures-home').exists()
                and not source_warnings(base, now, 20*60))
    except (OSError, KeyError, ValueError, TypeError):
        return False


def hourly():
    # Called under the same sync.lock as manual, solar and settings jobs.
    from settings import load_settings
    prefs = load_settings()
    now = datetime.now(TZ)
    plan = prefs.get('refresh_plan',DEFAULT)
    reason = job(now, plan)
    out = BASE/'output'
    if reason == 'idle':
        if all((out/f'display{i}.png').is_file() for i in (1,2)):
            return
        reason = 'repair'
    if reason == 'cache':
        if not source_warnings(BASE, now, 1800):
            return
        # Avoid pulling the same feeds just ahead of a non-hour pre-render.
        if any(0 < (target-LEAD-now).total_seconds() < 1800
               for target in targets(plan,now.date())):
            return
    print('Refresh trigger',reason,now.isoformat(),flush=True)
    if reason=='noon':
        (out/MARKER).unlink(missing_ok=True)
    healthy = True
    for script in ('ha_sync.py','calendar_sync.py'):
        try:
            subprocess.run([sys.executable,str(BASE/'app'/script)],check=True,timeout=150)
        except (subprocess.CalledProcessError,subprocess.TimeoutExpired):
            healthy = False
            print(script,'failed, retaining cached data',flush=True)
    if reason=='cache':
        return
    guests = (reason!='noon' or guest_due(prefs,now.date()) or
              effective(plan,now.date())['mode']!='solar' or
              any(not (out/f'display{i}.png').exists() for i in (3,4)))
    env = dict(os.environ, PAPERHOME_TRIGGER=reason,
               PAPERHOME_MAIN_ONLY='0' if guests else '1')
    subprocess.run([sys.executable, str(BASE/'app/render.py')],env=env,check=True)
    if (reason=='noon' and healthy and not source_warnings(BASE,datetime.now(TZ),1200)
            and not (out/'.render-pending').exists()):
        record = dict(date=now.date().isoformat(),images=image_stamps(BASE),sources=cache_stamps(BASE))
        with tempfile.NamedTemporaryFile('w',dir=out,delete=False) as f:
            json.dump(record,f)
        os.replace(f.name,out/MARKER)


if __name__=='__main__':
    hourly()
