"""Local wall-clock schedules and the ten-minute artwork lead."""
from runtime import TZ

from datetime import datetime, date, time, timedelta
from functools import lru_cache
from zoneinfo import ZoneInfo
from astral import Observer
from astral.sun import sunrise, sunset


import os
from runtime import BASE
COAST=Observer(float(os.getenv("PAPERHOME_LATITUDE","0")),float(os.getenv("PAPERHOME_LONGITUDE","0")))
DEFAULT=dict(mode='custom',times=['06:10','12:10','18:10'])
LEAD=timedelta(minutes=10)
DAY=timedelta(days=1)


@lru_cache(maxsize=64)
def boundaries(day):
    return tuple((fn(COAST,day,TZ)+timedelta(seconds=30)).replace(second=0,microsecond=0)
                 for fn in (sunrise,sunset))


def validate(body):
    if not isinstance(body,dict) or body.get('mode') not in ('solar','midday','custom'):
        raise ValueError('Choose a refresh schedule.')
    times=body.get('times',DEFAULT['times'])
    if not isinstance(times,list) or not 1<=len(times)<=6:
        raise ValueError('Choose one to six daily times.')
    minutes=[]
    for s in times:
        if not isinstance(s,str) or len(s)!=5 or ':' not in s:
            raise ValueError('Use HH:MM times.')
        v=time.fromisoformat(s)
        if v.strftime('%H:%M')!=s:
            raise ValueError('Use HH:MM times.')
        minutes.append(v.hour*60+v.minute)
    minutes.sort()
    if min(b-a for a,b in zip(minutes,minutes[1:]+[1440+minutes[0]]))<30:
        raise ValueError('Leave at least 30 minutes between refreshes.')
    return dict(mode=body['mode'],times=sorted(times))


def config():
    from settings import load_settings
    return load_settings().get('refresh_plan',DEFAULT)


def effective(p,day):
    if p.get('until') and day.isoformat()>=p['until']:
        return DEFAULT
    return p


def targets(p,day):
    p=effective(p,day)
    if p['mode']=='custom':
        return [datetime.combine(day,time.fromisoformat(s),TZ) for s in p['times']]
    rise,setting=boundaries(day)
    return [rise,setting] if p['mode']=='solar' else [rise,datetime.combine(day,time(12,10),TZ),setting]


def plan(p,now):
    # Cache enough exact UTC instants for outages, including the trial exit.
    slots=[]
    for i in range(-1,11):
        slots.extend(int(d.timestamp()*1000) for d in targets(p,now.date()+DAY*i))
    return sorted(set(slots))


def artwork_clock(now,p):
    """Only the scene selection looks ahead. Calendar, timestamps and events stay live."""
    target=datetime.fromtimestamp(now.timestamp()+LEAD.total_seconds(),TZ)
    if p.get('daylight_mode','automatic')=='manual':
        start=time.fromisoformat(p['night_start'])
        end=time.fromisoformat(p['night_end'])
        at=target.time()
        return end<=at<start if start>end else not start<=at<end
    rise,setting=boundaries(target.date())
    return rise<=target<setting


def due(now,p):
    minute=now.replace(second=0,microsecond=0)
    target=minute+LEAD
    # The normal hourly sync covers jobs on the hour.
    return minute.minute!=0 and target in targets(p,target.date())


if __name__=='__main__':
    # Minute check runs without importing the web stack or loading credentials.
    import sqlite3, json
    with sqlite3.connect((BASE/'data/private/settings.db').as_uri()+'?mode=ro',uri=True) as db:
        row=db.execute("SELECT value FROM settings WHERE key='refresh_plan'").fetchone()
    raise SystemExit(0 if due(datetime.now(TZ),json.loads(row[0]) if row else DEFAULT) else 1)
