"""Run the locally configured data sync and render under a single process lock."""
import fcntl
import subprocess
import sys
from pathlib import Path

BASE=Path(__file__).resolve().parents[1]
with (BASE/"data/private/sync.lock").open("a") as lock:
    fcntl.flock(lock,fcntl.LOCK_EX)
    for name in ("ha_sync.py","calendar_sync.py","render.py"):
        subprocess.run([sys.executable,str(BASE/"app"/name)],cwd=BASE/"app",check=True,timeout=180)
