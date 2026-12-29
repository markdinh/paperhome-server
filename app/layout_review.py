"""Bounded private archive of masked screen captures. No network or extra browser."""
import fcntl
import io
import json
import os
from pathlib import Path
import shutil
import tempfile
import time
from datetime import datetime,timezone

BASE=Path(__file__).resolve().parents[1]
ROOT=BASE/'data/private/layout-review'
AGE=21*86400
LIMIT=150_000_000
RESERVE=512*1024**2


def clean(root,now,incoming=0):
    files=[]
    for file in root.iterdir():
        if file.suffix not in ('.jpg','.json','.tmp') or not file.is_file():
            continue
        stat=file.stat()
        if now-stat.st_mtime>=AGE or file.suffix=='.tmp':
            file.unlink()
        else:
            files.append((stat.st_mtime,stat.st_blocks*512,file))
    used=sum(size for _,size,_ in files)
    while files and used+incoming>LIMIT:
        oldest=min(files)[2].stem
        for entry in list(files):
            if entry[2].stem==oldest:
                entry[2].unlink()
                used-=entry[1]
                files.remove(entry)


def store(root,stem,parts):
    root.mkdir(mode=0o700,parents=True,exist_ok=True)
    if root.is_symlink() or root.stat().st_mode&0o077:
        raise PermissionError('Private archive required')
    with (root/'.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        size=sum(((len(buf)+4095)//4096)*4096 for buf in parts.values())
        clean(root,time.time(),size)
        if size>LIMIT or shutil.disk_usage(root).free<RESERVE+size:
            return
        for ext,buf in parts.items():
            with tempfile.NamedTemporaryFile(dir=root,suffix='.tmp',delete=False) as f:
                f.write(buf)
            os.replace(f.name,root/(stem+ext))


def encode(path,panel,masks):
    from PIL import Image,ImageDraw
    with Image.open(path) as image:
        if image.size!=((1440,2560) if panel in (1,4) else (2560,1440)):
            raise ValueError('Unexpected dimensions')
        if panel in (3,4) and not masks:
            raise ValueError('Missing redaction geometry')
        draw=ImageDraw.Draw(image)
        for l,t,r,b,p in masks:
            draw.rectangle((l-p,t-p,r+p,b+p),fill='#879993')
        # Mask at full size before any downsampling. Strip ancillary image data.
        small=image.reduce(2).convert('RGB')
        small.info.clear()
        buf=io.BytesIO()
        small.save(buf,'JPEG',quality=78,subsampling=2)
        return buf.getvalue()


def capture(page,path,panel,edition,output):
    if Path(output)!=BASE/'output':
        return
    start=time.monotonic()
    try:
        edition={'am':'morning','pm':'afternoon','night':'evening'}.get(edition,edition)
        if edition not in ('morning','afternoon','evening'):
            return
        now=datetime.now(timezone.utc)
        stem=now.strftime('%Y%m%dT%H%M%S%fZ')+f'-{panel}-{edition}'
        info=page.evaluate(Path(__file__).with_suffix('.js').read_text(),dict(panel=panel,edition=edition))
        masks=info.pop('masks')
        jpg=encode(path,panel,masks)
        info.update(panel=panel,edition=edition,utc=now.isoformat(),masked=len(masks),
                    bytes=len(jpg),elapsed_ms=round(1000*(time.monotonic()-start)))
        store(ROOT,stem,{'.jpg':jpg,'.json':json.dumps(info).encode()})
        print('Layout review',panel,len(jpg),'bytes',info['elapsed_ms'],'ms',len(info['flags']),'flags',flush=True)
    except Exception as exc:
        print('Review skipped',panel,type(exc).__name__,flush=True)


if __name__=='__main__':
    if ROOT.exists():
        store(ROOT,'',{})
