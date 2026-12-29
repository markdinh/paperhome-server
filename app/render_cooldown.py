"""Shared by the dashboard, scheduled renderer and guest watcher."""
import time


def remaining(output, interval=None, numbers=(1,2,3,4)):
    # Published files survive restarts. Missing outputs need immediate repair.
    try:
        stamps = [(output / f"display{n}.png").stat().st_mtime for n in numbers]
        last = min(stamps) if interval is not None else max(stamps)
    except FileNotFoundError:
        return 0
    age = time.time() - last
    if age < 0 or age >= 600:
        return 0
    if interval is None:
        from settings import load_settings
        interval = load_settings().get("manual_refresh", {}).get("interval", 60)
    return max(0, interval - age)


def pending(output):
    return output / ".render-pending"
