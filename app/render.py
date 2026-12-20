"""Run the existing renderer, then publish the unquantized Chromium image."""
from pathlib import Path
import fcntl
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

def main():
    OUT.mkdir(exist_ok=True)
    with (OUT / ".render.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        with tempfile.TemporaryDirectory(prefix=".render-state-", dir=OUT) as temp:
            from render_status import track
            with track(OUT,"home"):
                render(Path(temp) / "fingerprint")
        # Even an unchanged home dashboard can have new guest content.
        from guest_refresh import refresh_locked
        refresh_locked(scheduled=True)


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
