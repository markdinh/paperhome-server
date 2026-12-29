"""Fingerprint both dashboard layouts before starting Chromium."""

import hashlib
import os
from pathlib import Path
import sys


def render_fingerprint(env, data, mode):
    # The footer clock records the render and must not trigger one.
    stable_data = {**data, "updated": ""}
    digest = hashlib.sha256()
    from main_profiles import PROFILE_KEY
    digest.update(PROFILE_KEY)
    digest.update(mode.encode())
    for name in ("dashboard_themed.html", "dashboard_landscape.html"):
        html = env.get_template(name).render(**stable_data).encode()
        digest.update(len(html).to_bytes(8, "big"))
        digest.update(html)
    return digest.hexdigest()


def begin_render(base, output, env, data):
    candidate = os.environ.get("PAPERHOME_RENDER_CANDIDATE")
    if not candidate:
        return None, None

    modefile = base / "data/private/color-mode"
    mode = modefile.read_text().strip() if modefile.exists() else "full"
    if mode not in ("full", "native"):
        raise ValueError("Unknown color mode")

    fingerprint = render_fingerprint(env, data, mode)
    state = output / ".render-fingerprint"
    outputs = ("original.png", "display1.png", "display1-native.png", "display2.png", "dashboard.html")
    if (os.getenv("PAPERHOME_MANUAL_RENDER") != "1"
            and state.is_file() and state.read_text() == fingerprint
            and all((output / name).is_file() and (output / name).stat().st_size for name in outputs)):
        print("Dashboard unchanged; kept existing display images.", flush=True)
        sys.exit(75)

    # A partial failure must leave no cache hit, even if old outputs still exist.
    state.unlink(missing_ok=True)
    return Path(candidate), fingerprint
