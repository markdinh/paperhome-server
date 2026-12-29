"""On-demand comparisons. Never poll a display or request a render."""
from datetime import datetime, timedelta
from pathlib import Path
import json
import statistics
import subprocess
from reliability import read, LABELS


def image_id(path):
    return f'{path.stem}-{path.stat().st_mtime_ns:x}'


def trend(samples, since):
    run=[]
    for row in samples:
        if row['at']<since or row['source']!='On battery':
            run=[]
            continue
        if run and (row['pct']>run[-1]['pct'] or row['at']-run[-1]['at']>timedelta(hours=26)):
            run=[]
        if row['pct']<100:
            run.append(row)
    if len(run)<3:
        return None
    hours=(run[-1]['at']-run[0]['at']).total_seconds()/3600
    loss=run[0]['pct']-run[-1]['pct']
    if hours>=24 and loss>=2:
        return round(loss*24/hours,2)


def graph(samples,now,days):
    paths=[]
    dots=[]
    last=None
    for r in samples:
        age=(now-r['at']).total_seconds()/86400
        if age>days:
            continue
        point=(round(10+300*(1-age/days),2),110-r['pct'])
        if last is None or r['at']-last['at']>timedelta(hours=26):
            paths.append([])
        paths[-1].append('%s,%s'%point)
        if r['source']!='On battery' or (last and r['pct']>last['pct']):
            dots.append(point)
        last=r
    return [' '.join(p) for p in paths],dots


def average(values):
    seq=list(values)
    return round(statistics.mean(seq),1) if seq else None


def summarize(data,base,layout,name,days):
    now=data['now']
    since=now-timedelta(days=7)
    latest=data['latest']
    samples=data['samples']
    recent=[c for c in data['cycles'] if c['start']>=since]
    updates=[c for c in recent if c['success'] and c['paint']]
    # Only count the next reported target. Replaced plans must not create misses.
    due=set()
    for i,c in enumerate(data['cycles']):
        if c.get('targets'):
            t=c['targets'][0]
            if since<=t<now-timedelta(minutes=30) and not any(
                    p.get('targets') and p['start']<t-timedelta(minutes=3)
                    and p['targets'][0]!=t for p in data['cycles'][i+1:]):
                due.add(t)
    matched=sum(any(t-timedelta(minutes=3)<=r['paint']<=t+timedelta(minutes=30)
                    for r in updates) for t in due)
    issues=list(data['source_warnings'])
    stale=not latest or now-latest['start']>timedelta(hours=24)
    if data['overdue']:
        issues.append('Scheduled update overdue')
    if data['cache_issue']:
        issues.append('Latest offline copy unavailable')
    if latest and not (latest['success'] and latest['paint']):
        issues.append('Cached frame' if latest.get('cached') else 'Latest update unconfirmed')
    if latest and latest.get('fallback'):
        issues.append('Native sleep fallback reported')
    if not data['verified'] or not data['plan']:
        issues.append('Future wakes unconfirmed')
    battery=samples[-1] if samples else None
    rate=trend(samples,since)
    eta=None
    if battery and battery['source']=='On battery':
        if battery['pct']<20:
            issues.append('Battery below 20%')
        if rate and now-battery['at']<timedelta(hours=24):
            eta=battery['at']+timedelta(days=max(0,battery['pct']-20)/rate)
    health=('Overdue' if data['overdue'] else 'Insufficient data' if stale or not battery
            else 'Attention' if issues else 'Healthy')
    path=base/'output'/('display'+layout['preview'].split('/')[-1])
    image=None
    try:
        stamp=datetime.fromtimestamp(path.stat().st_mtime,now.tzinfo)
        key=image_id(path)
        edition='Edition unavailable'
        reviews=base/'data/private/layout-review'
        for f in sorted(reviews.glob('*-'+path.stem[-1]+'-*.json'),reverse=True)[:3]:
            if abs(f.stat().st_mtime-stamp.timestamp())<90:
                meta=read(f)
                edition=str(meta.get('edition','')).title()+(' · Gallery' if meta.get('gallery') else '')
                break
        last=data['last'] or {}
        status=('App confirmed this image' if last.get('image')==key else
                'Different image last confirmed' if last.get('image') else 'Image match unknown')
        image=dict(edition=edition,stamp=stamp,status=status,url=layout['preview'])
    except OSError:
        pass
    return dict(name=name,layout=layout['layout'].replace('-',' ').title(),health=health,
        issues=issues,latest=latest,last=data['last'],plan=data['plan'],battery=battery,
        rate=rate,eta=eta,days=max(0,round((eta-now).total_seconds()/86400,1)) if eta else None,
        graph=graph(samples,now,days),image=image,updates=len(updates),due=len(due),matched=matched,
        downloads=sum(c['success'] for c in recent),cached=sum(bool(c.get('cached')) for c in recent),
        scheduled=sum(c['scheduled'] is True for c in recent),sessions=len(recent),
        duration=average((c['paint']-c['start']).total_seconds() for c in updates if c['paint']>=c['start']),
        gain=average(c['gain'] for c in recent if 'gain' in c),
        error=average(c['prediction_error'] for c in recent if 'prediction_error' in c),
        corrected=data['last_write'],charges=data['charges'][:5])


def overview(base,now):
    cutoff=now.timestamp()-7*86400
    state=read(base/'data/private/reliability.json')
    sources=[]
    for k,label in LABELS.items():
        rows=[r for r in state.get('observations',{}).get(k,[]) if r[0]>=cutoff]
        sources.append((label,len(rows),sum(r[1] for r in rows),sum(r[2] for r in rows)))
    alerts=[(datetime.fromtimestamp(t,now.tzinfo),key,active)
            for t,key,active in reversed(state.get('transitions',[]))]
    rows=[]
    for suffix in ('old','jsonl'):
        try:
            with (base/'output'/('.render-metrics.'+suffix)).open() as f:
                for line in f:
                    try:
                        row=json.loads(line)
                        if row['time']>=cutoff:
                            rows.append(row)
                    except (ValueError,KeyError,TypeError):
                        continue
        except OSError:
            pass
    sizes={}
    for title,path in [('Log files',Path('/var/log/paperhome')),('Masked archive',base/'data/private/layout-review')]:
        try:
            sizes[title]=round(sum(f.stat().st_size for f in path.iterdir() if f.is_file())/2**20,1)
        except OSError:
            pass
    try:
        uptime=subprocess.check_output(['systemctl','show','paperhome','-p','ActiveEnterTimestamp','--value'],
            timeout=2,text=True,stderr=subprocess.DEVNULL).strip()
    except (OSError,subprocess.SubprocessError):
        uptime=None
    return dict(sources=sources,alerts=alerts,sizes=sizes,started=uptime,batches=len(rows),
        home=sum(bool(r.get('main')) for r in rows),guest=sum(bool(r.get('guest')) for r in rows),
        elapsed=average(r['elapsed_ms']/1000 for r in rows if 'elapsed_ms' in r))
