"""PaperHome theme selection and safe artwork import, no network calls."""
from runtime import SITE
import base64, hashlib, io, json, re, shutil, tempfile, zipfile
from datetime import datetime, date, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo
from PIL import Image
from settings import load_settings

ROOT = Path(__file__).resolve().parents[1] / 'themes'
TZ = ZoneInfo(SITE["timezone"])
ART_TYPES=('.webp','.png')  # release packs ship WebP; imported or older artwork may be PNG


def art_file(directory,name):
    for suffix in ART_TYPES:
        path=directory/(name+suffix)
        if path.is_file(): return path
    return None


RELEASE_DEFAULT = 'vintage-california'  # from the published theme packs (docs/THEMES.md)
def default_id(site=SITE, root=ROOT):
    """Configured theme, else Vintage California once its pack is installed, else the generated demo."""
    installed=(root/RELEASE_DEFAULT/'theme.json').is_file() and art_file(root/RELEASE_DEFAULT/'artwork','sunny')
    return site.get('default_theme') or (RELEASE_DEFAULT if installed else 'demo-coast')
DEFAULT_ID = default_id()
PALETTE = [(0,0,0),(255,255,255),(0,0,255),(0,128,0),(255,0,0),(255,255,0)]
SCENES = ('sunny','foggy','rainy','night')
ACCENTS = {'green':'#008000','blue':'#0000ff','black':'#000000'}
FONTS = {'serif':'Liberation Serif','sans':'Liberation Sans'}
MAX_ZIP = 32*1024*1024
DECORATIONS = ('market','birds','citrus','breakfast')
DEFAULT = dict(evening_mode='gallery',theme_mode='rotate',fixed_theme=DEFAULT_ID,enabled_themes=[DEFAULT_ID],interval='weekly',order='shuffle',weekday=0,scene_mode='weather_time',fixed_scene='sunny',daylight_mode='automatic',night_start='18:00',night_end='06:00',artwork_prominence='balanced',adaptive_layout=True)

def manifest(data):
    if not isinstance(data,dict): raise ValueError('Invalid theme manifest')
    key = data.get('id',''); name=data.get('name','')
    if not isinstance(key,str) or not re.fullmatch(r'[a-z0-9][a-z0-9-]{0,47}',key): raise ValueError('Invalid theme ID')
    if not isinstance(name,str) or not 1<=len(name)<=80 or any(ord(c)<32 for c in name): raise ValueError('Invalid theme name')
    accent=data.get('accent','green'); font=data.get('font','serif')
    if accent not in ACCENTS or font not in FONTS: raise ValueError('Unsupported accent or font')
    return dict(id=key,name=name,accent=accent,font=font)

def placeholder(dest):
    """A theme folder with only its tracked theme.json (artwork not installed yet)."""
    return (dest.is_dir() and not dest.is_symlink() and (dest/'theme.json').is_file()
            and {p.name for p in dest.iterdir()} <= {'theme.json','artwork'}
            and not ((dest/'artwork').exists() and any((dest/'artwork').iterdir())))


def registry():
    result={}
    if not ROOT.exists(): return result
    for directory in sorted(ROOT.iterdir()):
        if directory.name.startswith('.') or not directory.is_dir() or directory.is_symlink(): continue
        try:
            m=manifest(json.loads((directory/'theme.json').read_text()))
            if directory.name!=m['id']: continue
            art=directory/'artwork'
            if not all(art_file(art,s) for s in ('sunny','foggy','rainy','botanical')): continue
            result[m['id']]={**m,'scenes':[s for s in SCENES if art_file(art,s)], 'artwork':[s for s in (*SCENES,'botanical',*DECORATIONS) if art_file(art,s)]}
        except (OSError,ValueError,TypeError): continue
    return result

def prefs():
    saved=load_settings().get('appearance',{})
    p={**DEFAULT,**saved} if isinstance(saved,dict) else dict(DEFAULT)
    themes=registry()
    if themes:
        if p['fixed_theme'] not in themes: p['fixed_theme']=DEFAULT_ID if DEFAULT_ID in themes else next(iter(themes))
        p['enabled_themes']=[x for x in p['enabled_themes'] if x in themes] or [p['fixed_theme']]
    return p

def validate_preferences(body, themes):
    if not isinstance(body,dict): raise ValueError('Invalid preferences')
    p={**DEFAULT,**{k:v for k,v in body.items() if k in DEFAULT}}
    for k, choices in {'evening_mode':('gallery','editorial','photo'),'theme_mode':('fixed','rotate'),'interval':('daily','weekly','monthly'),'order':('sequential','shuffle'),'scene_mode':('weather','weather_time','fixed','random'),'fixed_scene':SCENES,'daylight_mode':('automatic','manual'),'artwork_prominence':('minimal','balanced','prominent')}.items():
        if p[k] not in choices: raise ValueError('Invalid '+k)
    if type(p['weekday']) is not int or not 0<=p['weekday']<=6: raise ValueError('Invalid week start')
    for k in ('night_start','night_end'):
        if not isinstance(p[k],str) or not re.fullmatch(r'(?:[01]\d|2[0-3]):[0-5]\d',p[k]): raise ValueError('Invalid night time')
    if p['night_start']==p['night_end']: raise ValueError('Night start and end must differ')
    if type(p['adaptive_layout']) is not bool: raise ValueError('Invalid adaptive layout preference')
    if not isinstance(p['fixed_theme'],str) or p['fixed_theme'] not in themes: raise ValueError('Fixed theme is not installed')
    enabled=p['enabled_themes']
    if not isinstance(enabled,list) or not enabled or not all(isinstance(x,str) and x in themes for x in enabled): raise ValueError('Select at least one installed theme')
    p['enabled_themes']=list(dict.fromkeys(enabled))
    return p

def period_index(now,p):
    day=now.date()
    if p['interval']=='daily': return (day-date(1970,1,1)).days
    if p['interval']=='monthly': return now.year*12+now.month-1
    return (day-date(1970,1,5)-timedelta(days=p['weekday'])).days//7

def ordered(p,themes):
    ids=[x for x in p['enabled_themes'] if x in themes]
    if not ids: ids=[DEFAULT_ID] if DEFAULT_ID in themes else sorted(themes)
    if not ids: raise ValueError('No theme installed')
    if p['order']=='shuffle':
        # Stable shuffled cycle: deterministic across restarts, no adjacent repeats.
        ids=sorted(ids,key=lambda x:hashlib.sha256(('paperhome-v09:'+x).encode()).digest())
    return ids

def choose(p,themes,now,weather):
    if now.tzinfo is None: now=now.replace(tzinfo=TZ)
    now=now.astimezone(TZ)
    ids=ordered(p,themes); idx=period_index(now,p)
    active=p['fixed_theme'] if p['theme_mode']=='fixed' and p['fixed_theme'] in themes else ids[idx%len(ids)]
    nxt=active if p['theme_mode']=='fixed' else ids[(idx+1)%len(ids)]
    icon=weather.get('icon','cloud'); cond=str(weather.get('condition','')).strip().lower()
    # HA can still say clear-night at the morning render. The clock owns the boundary.
    if icon=='rain' or any(x in cond for x in ('rain','storm','hail','snow','lightning','pouring','drizzle')):
        daylight='rainy'
    elif icon=='sun' or cond in ('clear','clear-night','sunny'):
        daylight='sunny'
    else:
        daylight='foggy'
    from solar_plan import artwork_clock
    night=not artwork_clock(now,p)
    # Preserve weather priority for storms even at night; otherwise select night scene.
    if p['scene_mode']=='fixed': requested=p['fixed_scene']
    elif p['scene_mode']=='random': requested=SCENES[int(hashlib.sha256(f'{active}:{now.date()}'.encode()).hexdigest(),16)%len(SCENES)]
    elif p['scene_mode']=='weather_time' and night and daylight!='rainy': requested='night'
    else: requested=daylight
    scenes=themes[active]['scenes']
    scene=requested if requested in scenes else ('foggy' if 'foggy' in scenes else scenes[0])
    return dict(theme=active,next_theme=nxt,scene=scene,requested_scene=requested,period=idx,night=night)

def asset_path(key,scene):
    themes=registry()
    if key not in themes or scene not in (*SCENES,'botanical',*DECORATIONS): raise ValueError('Unknown artwork')
    path=art_file(ROOT/key/'artwork',scene)
    if path is None: raise ValueError('Artwork unavailable')
    return path

def data_uri(path):
    kind='webp' if path.suffix=='.webp' else 'png'
    return f'data:image/{kind};base64,'+base64.b64encode(path.read_bytes()).decode('ascii')

def apply_theme(data,now):
    themes=registry(); p=prefs(); p=validate_preferences(p,themes); result=choose(p,themes,now,data.get('weather',{})); m=themes[result['theme']]
    data['vintage_hero']=data_uri(asset_path(m['id'],result['scene']))
    data['vintage_botanical']=data_uri(asset_path(m['id'],'botanical'))
    data['premium_vintage']=m['id'] in ('vintage-california','coastal-woodblock','marine-layer')
    data['premium_family']=m['id']
    if data['premium_vintage']:
        choices=[x for x in ('market','birds','citrus','breakfast') if art_file(ROOT/m['id']/'artwork',x)]
        if choices:
            day=now.astimezone(TZ).date() if now.tzinfo else now.date()
            selected=choices[day.toordinal()%len(choices)]
            data['vintage_botanical']=data_uri(art_file(ROOT/m['id']/'artwork',selected))
    data['vintage_icon']=data.get('weather',{}).get('icon','cloud')
    if result['scene']=='night' or (result['night'] and result['scene']!='rainy'):
        data['vintage_icon']='night' if data['vintage_icon']=='sun' else 'cloud-night'
    elif result['scene']=='sunny' and data['vintage_icon'] in ('night','cloud-night'):
        data['vintage_icon']='sun'
    data['theme_accent']=ACCENTS[m['accent']]; data['theme_font']=FONTS[m['font']]
    data['artwork_prominence']=p['artwork_prominence']; data['adaptive_layout']=p['adaptive_layout']
    data['active_theme_name']=m['name']; data['active_scene']=result['scene']
    return result

def archive_theme(key, action):
    archive=ROOT/'.archive'
    archive.mkdir(mode=0o750, exist_ok=True)
    dest=archive/f'{key}-{action}-{datetime.now(TZ).strftime("%Y%m%d-%H%M%S-%f")}'
    (ROOT/key).rename(dest)
    return dest

def import_theme(blob, replace_id=None):
    if len(blob)>MAX_ZIP: raise ValueError('Theme ZIP exceeds 32 MiB')
    required={'sunny','foggy','rainy','botanical'}
    optional={'night',*DECORATIONS}
    try:
        with zipfile.ZipFile(io.BytesIO(blob)) as z:
            files=[x for x in z.infolist() if not x.is_dir()]
            names=[x.filename for x in files]
            art=[n for n in names if n not in ('theme.json','NOTICE.txt')]
            # Each artwork is artwork/<scene>.png or artwork/<scene>.webp, once.
            stems=[n[len('artwork/'):].rsplit('.',1)[0] for n in art]
            valid=all(n.startswith('artwork/') and n.count('/')==1 and n.endswith(ART_TYPES) for n in art)
            if (not valid or 'theme.json' not in names or len(names)!=len(set(names)) or len(stems)!=len(set(stems))
                    or not required.issubset(stems) or set(stems)-required-optional):
                raise ValueError('ZIP must contain theme.json, optional NOTICE.txt and required artwork (PNG or WebP); no other files')
            if sum(x.file_size for x in files)>48*1024*1024 or any(x.flag_bits&1 for x in files): raise ValueError('Oversized or encrypted ZIP')
            m=manifest(json.loads(z.read('theme.json')))
            ROOT.mkdir(parents=True,exist_ok=True)
            dest=ROOT/m['id']
            if replace_id is None:
                if (dest.exists() or dest.is_symlink()) and not placeholder(dest): raise ValueError('Theme ID already installed; use Update on its card')
            elif m['id']!=replace_id or replace_id not in registry():
                raise ValueError('ZIP theme ID must match the installed theme being updated')
            stage=Path(tempfile.mkdtemp(prefix='.import-',dir=ROOT))
            try:
                (stage/'artwork').mkdir(); (stage/'theme.json').write_text(json.dumps(m))
                if 'NOTICE.txt' in names:
                    notice=z.read('NOTICE.txt')
                    if len(notice)>16384: raise ValueError('NOTICE.txt exceeds 16 KiB')
                    text=notice.decode('utf-8')
                    if any(ord(c)<32 and c not in '\n\r\t' for c in text): raise ValueError('NOTICE.txt must be plain text')
                    (stage/'NOTICE.txt').write_text(text)
                pal=Image.new('P',(1,1)); pal.putpalette([c for rgb in PALETTE for c in rgb]+[0]*(768-18))
                for name in art:
                    data=z.read(name)
                    with Image.open(io.BytesIO(data)) as im:
                        kind='WEBP' if name.endswith('.webp') else 'PNG'
                        if im.format!=kind or getattr(im,'n_frames',1)!=1 or not 32<=im.width<=2400 or not 32<=im.height<=2400 or im.width*im.height>4_000_000: raise ValueError('Artwork must be a static PNG or WebP within size limits')
                        rgba=im.convert('RGBA'); bg=Image.new('RGBA',im.size,'white'); bg.alpha_composite(rgba)
                        rgb=bg.convert('RGB')
                        # Re-encoding strips metadata; lossless WebP (VP8L) stays lossless.
                        if kind=='WEBP' and data[12:16]==b'VP8L': rgb.save(stage/name,'WEBP',lossless=True,method=6)
                        elif kind=='WEBP': rgb.save(stage/name,'WEBP',quality=92,method=6)
                        else: rgb.save(stage/name,optimize=True)
                previous=None
                if replace_id is not None:
                    previous=archive_theme(replace_id,'updated')
                if replace_id is None and placeholder(dest):
                    kept=(dest/'theme.json').read_bytes()
                    try:
                        if manifest(json.loads(kept))==m: (stage/'theme.json').write_bytes(kept)  # leave the tracked file unchanged
                    except ValueError: pass
                    shutil.rmtree(dest)
                try:
                    stage.rename(dest)
                except OSError:
                    if previous is not None: previous.rename(dest)
                    raise
            finally:
                if stage.exists(): shutil.rmtree(stage)
    except (zipfile.BadZipFile, OSError, RuntimeError, Image.DecompressionBombError, TypeError) as e:
        raise ValueError('Invalid or unreadable theme ZIP') from e
    return m
