"""Orientation-aware home cache. Only the existing photo job calls prepare()."""
import json, os, tempfile, logging
from datetime import timedelta
from daily_photo import CACHE, API, HEADERS, read_day, download, httpx
PAIR = CACHE.parent/'evening-pairs'

def matches(w,h,wide):
    r=w/h
    return (1.33 <= r <= 2.22) if wide else (.45 <= r <= .78)

def candidates(day,wide):
    # Batch metadata first. Never download a photograph to learn its orientation.
    dates=[day-timedelta(days=365+i) for i in range(40)]
    with httpx.Client(headers=HEADERS,timeout=10) as client:
        def query(**args):
            reply=client.get(API,params=dict(format='json',formatversion=2,**args))
            reply.raise_for_status()
            return reply.json()
        names=query(action='expandtemplates',prop='wikitext',
            text='~'.join('{{Potd/'+d.isoformat()+'}}' for d in dates))['expandtemplates']['wikitext'].split('~')
        byname={'File:'+name.strip().replace('_',' '):d for name,d in zip(names,dates)
                if name.strip() and not any(c in name for c in '{}|')}
        pages=query(action='query',prop='imageinfo',iiprop='size',titles='|'.join(byname))['query']['pages']
        ranked=[]
        for page in pages:
            if page['title'] not in byname or not page.get('imageinfo'): continue
            info=page['imageinfo'][0]
            w,h=info['width'],info['height']
            if w>=1280 and h>=1080 and matches(w,h,wide):
                d=byname[page['title']]
                ranked.append((abs(w/h/(16/9 if wide else 9/16)-1),d))
        return [d for _,d in sorted(ranked)]

def folder(wide):
    return PAIR/('landscape' if wide else 'portrait')

def get(day,wide):
    for offset in range(3):
        entry=read_day(day-timedelta(days=offset),folder(wide))
        if entry:
            entry.pop('portrait',None)
            return entry

def prepare(today):
    for wide in (False,True):
        path=folder(wide)
        path.mkdir(mode=0o700,parents=True,exist_ok=True)
        for p in [*path.glob('????-??-??.json'), *path.glob('????-??-??.miss')]:
            if p.stem < (today-timedelta(days=2)).isoformat(): p.unlink()
        for day in (today,today+timedelta(days=1)):
            if read_day(day,path): continue
            miss=path/(str(day)+'.miss')
            try:
                # A failed search is retried once per calendar day, not every hour.
                if miss.read_text().strip()==today.isoformat(): continue
            except OSError:
                pass
            try:
                entry=read_day(day,CACHE)
                if not entry: continue
                if not matches(entry['width'],entry['height'],wide):
                    recent={read_day_from_file(p) for p in path.glob('????-??-??.json')}
                    for d in [d for d in candidates(day,wide) if str(d) not in recent][:3]:
                        try:
                            entry=download(d)
                            if matches(entry['width'],entry['height'],wide): break
                        except (ValueError,KeyError,IndexError,httpx.HTTPError,OSError):
                            continue
                    else:
                        logging.warning('No matching photo for %s %s; next search tomorrow',day,path.name)
                        miss.write_text(today.isoformat())
                        continue
                entry['original_day']=entry['day']
                entry['day']=str(day)
                if not wide:
                    if not entry.get('portrait'): continue
                    entry['image']=entry['portrait']
                entry['portrait']=None
                with tempfile.NamedTemporaryFile('w',dir=path,delete=False) as f:
                    json.dump(entry,f)
                os.replace(f.name,path/(str(day)+'.json'))
                print('Ready',day,path.name,entry['original_day'],entry['width'],entry['height'],flush=True)
            except Exception:
                logging.exception('Photo selection failed for %s %s',day,path.name)

def read_day_from_file(p):
    try: return json.loads(p.read_text()).get('original_day')
    except (OSError,ValueError): return None

def short_caption(value):
    text=value.split('. ')[0].strip().rstrip('.')
    if len(text)<=45: return text
    for sep in (', ', ' — ', ' (', ' in ', ' and ', ' near ', ' from ', ' over ', ' at '):
        lead=text.split(sep)[0]
        if 10<=len(lead)<=46: return lead
    return text[:44].rsplit(' ',1)[0]+'…'

def attach(data,mode):
    e=data['edition']
    if e['period']!='evening': return
    data['evening_mode']=mode
    for wide in (False,True):
        photo=get(e['date'],wide)
        if photo:
            photo['short_caption']=short_caption(photo['caption'])
            photo['shade']=dict(top=.55,bottom=.71)
            if wide: data['wide_edition']=dict(e,photo=photo)
            else: e['photo']=photo
