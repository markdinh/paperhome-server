"""Optional NOAA tide predictions for the guest screens.

Enabled by a ``tides`` object in the installation config, for example
``{"station": "<NOAA station id>", "name": "Local tidepools", "area": "Marine reserve", "link": "https://..."}``.
Without it the tide panel is omitted.
"""
from datetime import datetime, timedelta, timezone
import base64
import io
import json
import math
import os
import tempfile
import httpx
from solar_plan import TZ, boundaries, LEAD
from runtime import SITE

TIDES=SITE.get('tides') or {}
STATION=str(TIDES.get('station',''))
ENDPOINT='https://api.tidesandcurrents.noaa.gov/api/prod/datagetter'
RESERVE=TIDES.get('link','')
DAY=timedelta(days=1)


def predictions(now,folder):
    path=folder/'tide-hilo.json'
    today=now.date()
    rows=[]
    try:
        cache=json.loads(path.read_text())
        if cache['station']==STATION and isinstance(cache['rows'],list):
            rows=cache['rows']
            if cache['day']==today.isoformat() and rows:
                return rows
    except (ValueError,KeyError,OSError,TypeError):
        pass
    # GMT avoids the repeated local hour at the end of daylight saving.
    params=dict(station=STATION,product='predictions',application='PaperHome',
                begin_date=today.strftime('%Y%m%d'),end_date=(today+14*DAY).strftime('%Y%m%d'),
                datum='MLLW',units='english',time_zone='gmt',interval='hilo',format='json')
    try:
        response=httpx.get(ENDPOINT,params=params,timeout=4,trust_env=False)
        response.raise_for_status()
        fresh=[]
        for item in response.json()['predictions']:
            stamp=datetime.strptime(item['t'],'%Y-%m-%d %H:%M').replace(tzinfo=timezone.utc)
            level=float(item['v'])
            if item['type'] not in ('H','L') or not math.isfinite(level):
                raise ValueError('Invalid prediction')
            fresh.append([int(stamp.timestamp()),item['type'],level])
        if len(fresh)<40 or any(not 0<b[0]-a[0]<18*3600 for a,b in zip(fresh,fresh[1:])):
            raise ValueError('Incomplete tide predictions')
        rows=fresh
        with tempfile.NamedTemporaryFile('w',dir=folder,delete=False) as f:
            json.dump(dict(station=STATION,day=today.isoformat(),rows=rows),f)
        os.replace(f.name,path)
    except (httpx.HTTPError,ValueError,TypeError,KeyError,OSError) as exc:
        print('Tide predictions unavailable',type(exc).__name__,flush=True)
    return rows


def outlook(rows,now,departure=None):
    def label(t):
        day=t.date()
        prefix='Today' if day==now.date() else 'Tomorrow' if day==now.date()+DAY else t.strftime('%a %b %-d')
        return prefix+' '+t.strftime('%-I:%M %p')
    events=[]
    best=None
    horizon=min(now.date()+6*DAY,departure) if departure else now.date()+6*DAY
    for ts,kind,feet in rows:
        t=datetime.fromtimestamp(ts,TZ)
        if ts<=now.timestamp():
            continue
        if len(events)<2:
            if ts-now.timestamp()>26*3600:
                return None
            events.append(dict(kind='Low' if kind=='L' else 'High',time=label(t),
                               height=f'{round(feet,1) or 0:.1f} ft'.replace('-','−')))
        if kind!='L' or feet>1 or t.date()>horizon or t-now<timedelta(minutes=30):
            continue
        # Conservative year-round subset of county hours, leaving walking time.
        sunset=boundaries(t.date())[1]
        if t.hour*60+t.minute<510 or t>min(sunset,t.replace(hour=17,minute=0))-timedelta(minutes=30):
            continue
        if best is None or feet<best[0]:
            best=(feet,t)
    if len(events)<2:
        return None
    return dict(events=events,visit=label(best[1]) if best else None,
                low=f'{round(best[0],1) or 0:.1f} ft'.replace('-','−') if best else None)


def conditions(now,live):
    sunrise,sunset=boundaries(now.date())
    if now>=sunset:
        sunrise=boundaries(now.date()+DAY)[0]
    light=('Sunrise '+sunrise.strftime('%-I:%M %p') if now<sunrise
           else 'Sunset '+sunset.strftime('%-I:%M %p'))
    try:
        record=live['household_outlook']['hours']
        if not 0<=now.timestamp()-record['at']<=21600:
            return light
        first=int(now.replace(minute=0,second=0,microsecond=0).timestamp())
        hourly={ts:wind for ts,rain,wind in record['value']}
        speeds=[hourly[first+i*3600] for i in range(6)]
        return light+' · Wind to '+str(max(speeds))+' mph over 6h'
    except (KeyError,TypeError,ValueError,AttributeError):
        return light


def guest_tides(base,now,stay,live=None):
    if not STATION:
        return None
    try:
        # Use the same solar lead as the dashboard artwork.
        target=next((t for t in boundaries(now.date()) if now<=t<=now+LEAD),now)
        result=outlook(predictions(now,base/'data/private'),target,stay['departure'] if stay else None)
        if result:
            result['conditions']=conditions(target,live)
            result['name']=TIDES.get('name','Tidepools')
            result['area']=TIDES.get('area','Tide outlook')
            result['title']=TIDES.get('title','Tides')
            if RESERVE:
                import qrcode
                buf=io.BytesIO()
                qrcode.make(RESERVE,box_size=4,border=4).save(buf,format='PNG')
                result['qr']='data:image/png;base64,'+base64.b64encode(buf.getvalue()).decode()
        return result
    except Exception as exc:
        print('Guest tide panel skipped',type(exc).__name__,flush=True)
        return None
