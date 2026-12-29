"""Optional, bounded Home Assistant weather detail for the two household layouts."""
from datetime import datetime, timedelta
import math
import re

RAIN = 30
WIND = 15
MPH = {'mph':1, 'km/h':.621371, 'm/s':2.23694, 'kn':1.15078, 'knots':1.15078}


def instant(row):
    t=datetime.fromisoformat(row['datetime'].replace('Z','+00:00'))
    if not t.tzinfo:
        raise ValueError('Missing forecast time zone')
    return int(t.timestamp())


def hours(rows,unit):
    result=[]
    for row in rows[:36]:
        try:
            rain=float(row['precipitation_probability'])
            wind=float(row['wind_speed'])*MPH[unit]
            if 0<=rain<=100 and 0<=wind<=300:
                result.append([instant(row),round(rain),round(wind)])
        except (KeyError,TypeError,ValueError,OverflowError):
            continue
    return result


def narrative(text):
    # Preserve full NWS sentences. The temperature range is already in the heading.
    parts=re.split(r'(?<=[.!?])\s+', ' '.join(text.split()))
    result=''
    for line in parts:
        if re.match(r'(High |Low |New rainfall amounts|New precipitation amounts)',line,re.I):
            continue
        if len(result)+len(line)<141:
            result=(result+' '+line).strip()
    return result


def collect(cache,now,client,url,entity,attrs,hourly=None):
    detail=cache.setdefault('household_outlook',{})
    def fetch(domain,action,kind):
        reply=client.post(url+'/api/services/'+domain+'/'+action+'?return_response',
                          json=dict(entity_id=entity,type=kind),timeout=3)
        reply.raise_for_status()
        return reply.json()['service_response'][entity]['forecast']

    for key in ('hours','descriptions'):
        try:
            previous=detail.get(key,{})
            if previous.get('entity')==entity and 0<=now.timestamp()-previous['at']<600:
                continue
            if key=='hours':
                rows=hourly or fetch('weather','get_forecasts','hourly')
                value=hours(rows,attrs.get('wind_speed_unit'))
                if len(value)<12:
                    continue
            else:
                rows=fetch('nws','get_forecasts_extra','twice_daily')
                value={datetime.fromtimestamp(instant(x),now.tzinfo).date().isoformat():
                       narrative(x['detailed_description']) for x in rows if x.get('is_daytime') and x.get('detailed_description')}
            if value:
                detail[key]=dict(at=now.timestamp(),entity=entity,value=value)
        except Exception as exc:
            print('Optional outlook unavailable',key,type(exc).__name__,flush=True)


def context(cache,now,night):
    try:
        record=cache['household_outlook']['descriptions' if night else 'hours']
        if not 0<=now.timestamp()-record['at']<=6*3600:
            return {}
        if night:
            return dict(nws_summary=record['value'].get((now.date()+timedelta(days=1)).isoformat(),''))
        index={t:(r,w) for t,r,w in record['value']}
        first=int(now.replace(minute=0,second=0,microsecond=0).timestamp())
        rows=[]
        for i in range(12):
            t=first+i*3600
            r,w=index[t]
            clock=datetime.fromtimestamp(t,now.tzinfo)
            rows.append(dict(label=clock.strftime('%-I %p'),midnight=clock.hour==0,rain=r,wind=w))
        if any(x['rain']>=RAIN or x['wind']>=WIND for x in rows):
            return dict(hourly_graph=rows,wind_scale=max(25,math.ceil(max(x['wind'] for x in rows)/5)*5))
    except (TypeError,ValueError,KeyError,AttributeError,OverflowError):
        pass
    return {}
