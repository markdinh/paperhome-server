"""Retain valid daily forecast extrema from the renderer, never across dates."""
from runtime import BASE

import json
import math
import os
import tempfile
from pathlib import Path


def valid(value):
    if isinstance(value, bool):
        return False
    try:
        return math.isfinite(float(value))
    except (TypeError, ValueError):
        return False


def retain_daily_forecast(data, now, cache_path=None):
    weather = data.get('weather')
    if not isinstance(weather, dict):
        return
    path = Path(cache_path or BASE/'data/private/daily_forecast.json')
    day = now.date().isoformat()
    location = str(data.get('location', ''))
    record = {'date': day, 'location': location}
    try:
        try:
            old = json.loads(path.read_text())
        except (OSError, ValueError):
            old = {}
        if not isinstance(old, dict) or old.get('date') != day or old.get('location') != location:
            old = {}
        for key in ('high', 'low'):
            if valid(weather.get(key)):
                record[key] = weather[key]
            elif valid(old.get(key)):
                record[key] = old[key]
                weather[key] = old[key]
        if record == old or not any(k in record for k in ('high', 'low')):
            return
        fd, temp = tempfile.mkstemp(prefix='.daily-forecast-', dir=path.parent)
        try:
            with os.fdopen(fd, 'w') as stream:
                json.dump(record, stream)
            os.replace(temp, path)
        finally:
            if os.path.exists(temp):
                os.unlink(temp)
    except OSError as exc:
        print(f'Daily forecast cache unavailable: {type(exc).__name__}', flush=True)
