"""Run the existing renderer, then publish the unquantized Chromium image."""
from pathlib import Path
import fcntl
import time, resource, json
import subprocess, sys, os, tempfile, shutil
from PIL import Image
BASE=Path(__file__).resolve().parents[1]
OUT=BASE/'output'

def publish(src,dst):
    fd,p=tempfile.mkstemp(prefix='.publish-',dir=dst.parent)
    os.close(fd)
    try:
        shutil.copyfile(src,p); os.chmod(p,0o644); os.replace(p,dst)
    finally:
        if os.path.exists(p): os.unlink(p)

def guest_images_needed():
    """Guest images are rendered only while a stay is active or a display shows a guest layout.

    PAPERHOME_MAIN_ONLY=0/1 from a caller still decides; missing guest images are always rendered.
    """
    choice = os.getenv('PAPERHOME_MAIN_ONLY')
    if choice in ('0', '1'):
        return choice == '0'
    if not all((OUT/f'display{n}.png').is_file() for n in (3, 4)):
        return True
    from datetime import datetime
    from efficiency import TZ, guest_due
    from settings import load_settings
    return guest_due(load_settings(), datetime.now(TZ).date())


def main():
    OUT.mkdir(exist_ok=True)
    with (OUT / ".render.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        from render_cooldown import pending, remaining
        began = time.monotonic()
        # A caller's main-only request leaves a queued full publication pending.
        # Otherwise the guest rule decides, and the queued publication is satisfied either way.
        main_only = os.getenv('PAPERHOME_MAIN_ONLY') == '1'
        guests = not main_only and guest_images_needed()
        images = [OUT/f'display{i}.png' for i in range(1,5)]
        def stamps():
            return [p.stat().st_mtime_ns if p.exists() else 0 for p in images]
        before = stamps()
        manual = os.getenv("PAPERHOME_MANUAL_RENDER") == "1"
        # Manual jobs already checked under sync.lock before syncing sources.
        if not manual and (delay := remaining(OUT, numbers=(1,2,3,4) if guests else (1,2))):
            pending(OUT).touch()
            print(f"Render queued during shared cooldown ({delay:.1f}s remaining).", flush=True)
            return
        with tempfile.TemporaryDirectory(prefix=".render-state-", dir=OUT) as temp:
            from render_status import track
            with track(OUT,"home"):
                render(Path(temp) / "fingerprint")
        # Do not consume a pending full publication on a main-only request.
        if guests:
            from guest_refresh import refresh_locked
            refresh_locked(scheduled=True, force=manual)
        if not main_only:
            pending(OUT).unlink(missing_ok=True)
        after = stamps()
        usage = resource.getrusage(resource.RUSAGE_CHILDREN)
        record = dict(trigger=os.getenv("PAPERHOME_TRIGGER","scheduled-or-admin"),
                      time=time.time(), elapsed_ms=round((time.monotonic()-began)*1000),
                      child_peak_kib=usage.ru_maxrss, main=before[:2]!=after[:2],
                      guest=before[2:]!=after[2:])
        try:
            with (OUT/".render-metrics.jsonl").open("a") as log:
                log.write(json.dumps(record)+"\n")
            if (OUT/".render-metrics.jsonl").stat().st_size>262144:
                (OUT/".render-metrics.jsonl").replace(OUT/".render-metrics.old")
        except OSError as exc:
            print("Metrics unavailable",type(exc).__name__,flush=True)


def render(candidate):
    original=OUT/'original.png'; native=OUT/'display1.png'
    before=original.stat().st_mtime_ns if original.exists() else None
    result = subprocess.run(
        [sys.executable, str(Path(__file__).with_name("render_v011a.py")), *sys.argv[1:]],
        env={**os.environ, "PAPERHOME_RENDER_CANDIDATE": str(candidate)},
    )
    if result.returncode == 75:
        return
    result.check_returncode()
    if original.stat().st_mtime_ns==before: raise RuntimeError('Original image not refreshed')
    for p in (original,native):
        with Image.open(p) as im:
            assert im.format=='PNG' and im.size==(1440,2560), f'Invalid output: {p}'
            im.verify()
    publish(native,OUT/'display1-native.png')
    modefile=BASE/'data/private/color-mode'
    mode=modefile.read_text().strip() if modefile.exists() else 'full'
    if mode=='full': publish(original,native)
    elif mode!='native': raise ValueError('Unknown color mode')
    if candidate.is_file():
        candidate.replace(OUT / ".render-fingerprint")
    version = (BASE / 'VERSION').read_text().strip()
    print(f'PaperHome v{version} output: {mode}, {native.stat().st_size:,} bytes')
if __name__=='__main__': main()
