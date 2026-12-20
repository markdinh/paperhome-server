"""Request fresh shopping entities before the unchanged PaperHome HA sync."""
from pathlib import Path
import subprocess
import sys
import httpx
from settings import load_settings


def refresh_shopping(config, client_factory=httpx.Client):
    entities = list(dict.fromkeys(e for e in config.get('grocery_entities', [])
                                  if isinstance(e, str) and e.startswith('todo.')))
    url = str(config.get('ha_url', '')).rstrip('/')
    token = config.get('ha_token')
    if not entities or not url or not token:
        return
    try:
        with client_factory(timeout=45, follow_redirects=False, trust_env=False,
                            headers={'Authorization': f'Bearer {token}'}) as client:
            response = client.post(url + '/api/services/homeassistant/update_entity',
                                   json={'entity_id': entities})
            response.raise_for_status()
        print(f'Shopping: refresh requested for {len(entities)} entity(s)', flush=True)
    except httpx.HTTPError as exc:
        # Do not discard previously available items or prevent weather/calendar updates.
        status = f' (HTTP {exc.response.status_code})' if isinstance(exc, httpx.HTTPStatusError) else ''
        print(f'Shopping: refresh failed{status}; continuing with available HA data', file=sys.stderr, flush=True)


if __name__ == '__main__':
    refresh_shopping(load_settings())
    subprocess.run([sys.executable, str(Path(__file__).with_name('ha_sync_v111.py')), *sys.argv[1:]], check=True)
