"""Bounded cache-only retries and persistent Home Assistant alerts."""
from datetime import datetime, timedelta
from pathlib import Path
import json
import os
import sys
import subprocess
import tempfile

BASE = Path(__file__).resolve().parents[1]
LIMITS = {'weather':6,'shopping':12,'calendar':6}
LABELS = {'weather':'Forecast','shopping':'Shopping','calendar':'Calendar'}


def read(path):
    try:
        return json.loads(path.read_text())
    except (ValueError,OSError):
        return {}


def save(path, state):
    with tempfile.NamedTemporaryFile('w',dir=path.parent,delete=False) as f:
        json.dump(state,f)
    os.replace(f.name,path)


def date(value):
    try:
        parsed = datetime.fromisoformat(value)
        return parsed if parsed.tzinfo else None
    except (ValueError,TypeError):
        return None


def sources(base):
    folder=base/'data/private'
    ha=read(folder/'ha_cache.json')
    cal=read(folder/'calendar_cache.json')
    errors=ha.get('errors') or {}
    lists=ha.get('grocery_lists',{})
    shopping=min((v.get('updated','') for v in lists.values()),default=None)
    return {
        'weather':(date(ha.get('weather_updated')), 'weather' in errors, date(ha.get('weather_attempt',ha.get('last_attempt')))),
        'shopping':(date(shopping), any(k.startswith('todo.') for k in errors),date(ha.get('shopping_attempt',ha.get('last_attempt')))),
        'calendar':(date(cal.get('last_success')),bool(cal.get('errors')),date(cal.get('last_attempt')))}


def photo_day(base,now):
    for i in (0,1):
        day=now.date()-timedelta(days=i)
        path=base/'data/private/commons-days'/(day.isoformat()+'.json')
        if path.is_file() and path.stat().st_size>0:
            return day


def freshness(base,now):
    rows=[(LABELS[k],at.astimezone(now.tzinfo).strftime('%b %-d · %-I:%M %p') if at else 'No record',failed)
          for k,(at,failed,_) in sources(base).items()]
    day=photo_day(base,now)
    return rows+[('Daily photo',day.strftime('%b %-d') if day else 'No record',day!=now.date())]


def retries(state,info,now):
    for key,(_,failed,attempt) in info.items():
        if not failed:
            state.pop(key,None)
            continue
        if not attempt:
            continue
        job=state.setdefault(key,dict(count=0))
        # Each normal pull starts a new retry budget, even after a sustained outage.
        if job.get('attempt')!=attempt.isoformat():
            job.update(count=0,attempt=attempt.isoformat())
        if job['count']<2 and now-attempt>=timedelta(minutes=(5,10)[job['count']]):
            job['count']+=1
            yield key


def retry(key):
    if key=='calendar':
        import calendar_sync
        calendar_sync.sync()
    else:
        import ha_sync_v111
        if key=='shopping':
            from ha_sync import refresh_shopping
            from settings import load_settings
            refresh_shopping(load_settings())
        ha_sync_v111.sync(only=key)


def alerts(base,state,now):
    desired={}
    # Reopen diagnostic logs only when inputs change or a deadline arrives.
    deadlines=[now.timestamp()+3600]
    def due(at):
        if at>now.timestamp():
            deadlines.append(at)
    for key,(at,failed,_) in sources(base).items():
        # Normal overnight gaps should not set off an alert.
        if failed and at:
            due(at.timestamp()+LIMITS[key]*3600)
        if failed and (not at or now-at>=timedelta(hours=LIMITS[key])):
            when=at.astimezone(now.tzinfo).strftime('%b %-d at %-I:%M %p') if at else 'never'
            desired[key]=f'{LABELS[key]} sync failed. Last successful pull: {when}. Check Display Monitor.'
    if photo_day(base,now)==now.date():
        state.pop('missing_photo',None)
    elif now.timestamp()-state.setdefault('missing_photo',now.timestamp())>=86400:
        desired['photo']='The daily photograph has been unavailable for 24 hours.'
    if 'missing_photo' in state:
        due(state['missing_photo']+86400)
    from manual_refresh import DISPLAYS
    from display_monitor import snapshot
    for n,ip in enumerate(DISPLAYS,1):
        path=Path('/var/log/paperhome')/f'tizen-diagnostics-{ip}.log'
        snap=snapshot(path,now,grace=30)
        deadline=snap.get('wake_deadline')
        if deadline:
            due(deadline.timestamp()+1)
        if snap['overdue']:
            desired[f'wake{n}']=f'Display {n} has no confirmed update 30 minutes after its scheduled wake.'
        samples=snap['samples']
        if samples and samples[-1]['pct']<20 and samples[-1]['source']=='On battery':
            desired[f'battery{n}']=f"Display {n} battery is at {samples[-1]['pct']}%."
    state['next']=min(deadlines)
    return desired


def notify(active,desired,post):
    for key in sorted(active.keys() | desired.keys()):
        if active.get(key)==desired.get(key):
            continue
        action='create' if key in desired else 'dismiss'
        body=dict(notification_id='paperhome_'+key)
        if action=='create':
            body.update(title='PaperHome',message=desired[key])
        try:
            post(action,body)
        except Exception as exc:
            print('Notification delivery failed',key,type(exc).__name__,flush=True)
            continue
        if action=='create':
            active[key]=desired[key]
        else:
            active.pop(key,None)


def observe(state, now, info, previous, active):
    # Record observed transitions, never payloads, list contents or credentials.
    for key,(success,failed,attempt) in info.items():
        if not attempt:
            continue
        history=state.setdefault('observations',{}).setdefault(key,[])
        stamp=int(attempt.timestamp())
        if not history or history[-1][0]!=stamp:
            history.append([stamp, bool(success and not failed), bool(success and failed)])
            del history[:-512]
    for key in previous.keys() | active.keys():
        if (key in previous)!=(key in active):
            events=state.setdefault('transitions',[])
            events.append([int(now.timestamp()),key,key in active])
            del events[:-64]


def check():
    # Skip log parsing and web framework imports between syncs and panel activity.
    from solar_plan import TZ
    now=datetime.now(TZ)
    path=BASE/'data/private/reliability.json'
    state=read(path)
    private=path.parent
    inputs=[private/'ha_cache.json',private/'calendar_cache.json',
            private/'commons-days'/(now.date().isoformat()+'.json'),
            *sorted(Path('/var/log/paperhome').glob('tizen-diagnostics-*.log'))]
    stamps=[f.stat().st_mtime_ns if f.exists() else None for f in inputs]
    if state.get('inputs')==stamps and now.timestamp()<state.get('next',0):
        return
    before=json.dumps(state)
    state.update(inputs=stamps,next=now.timestamp()+600)
    jobs=state.setdefault('jobs',{})
    attempted=False
    for key in retries(jobs,sources(BASE),now):
        try:
            subprocess.run([sys.executable,str(Path(__file__).resolve()),key],timeout=35,check=True,
                           stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        except subprocess.SubprocessError as exc:
            print('Retry failed',key,type(exc).__name__,flush=True)
        _,failed,at=sources(BASE)[key]
        print('Retry',key,'incomplete' if failed else 'recovered',flush=True)
        if at:
            jobs[key]['attempt']=at.isoformat()
        # Release the shared lock between failed sources, keeping wakes responsive.
        attempted=True
        break
    desired=alerts(BASE,state,now)
    active=state.setdefault('alerts',{})
    previous=active.copy()
    if active!=desired:
        import httpx
        from settings import load_settings
        config=load_settings()
        def post(action,body):
            url=config['ha_url'].rstrip('/')+'/api/services/persistent_notification/'+action
            httpx.post(url,headers={'Authorization':'Bearer '+config['ha_token']},
                       json=body,timeout=5,trust_env=False).raise_for_status()
        notify(active,desired,post)
    observe(state,now,sources(BASE),previous,active)
    if attempted or active!=desired or any(j['count']<2 for j in jobs.values()):
        state['next']=0
    if before!=json.dumps(state):
        save(path,state)


if __name__=='__main__':
    if len(sys.argv)==2 and sys.argv[1] in LIMITS:
        retry(sys.argv[1])
    else:
        check()
