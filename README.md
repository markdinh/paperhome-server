# PaperHome Server

A self-hosted dashboard renderer and backend for Samsung E-Paper displays, built with FastAPI, Jinja2, Playwright/Chromium and Pillow. Companion app: [PaperHome](https://github.com/markdinh/paperhome).

**Server 2.7.0** ([release notes](https://github.com/markdinh/paperhome-server/releases/tag/v2.7.0)). This repository is the single codebase for both the public demo and the maintainer's own installation. Household settings live outside the repository (see *Configuration*). Compatible with PaperHome clients 0.4.19 and 0.4.20. Private data, credentials, logs and deployment archives are not included. The demo generates neutral artwork and fictional dashboard data locally. It is independent of Samsung.

## Features

- Portrait 1440×2560 and landscape 2560×1440 rendering, guest layouts, daily editions, theme rotation and typography controls.
- Optional Google Calendar (read-only scopes), Home Assistant weather and to-do entities.
- Solar or fixed wake scheduling and display protocol with HTTP Date and upcoming wake headers.
- Optional manual render requests and a separately hosted guest shopping service.
- Display Monitor for one or two panels: battery comparison and recharge projection, clock drift, refresh reliability, image previews, data freshness, rendering efficiency and server resources.
- Batched or per-message display diagnostics (client 0.4.19+ batches), optional per-display package rollout host (`deploy/panel_host.py`).
- No accounts, real weather, guest details, external photo fetching or RSS requests are required for the demo.

## Quick start (Linux, Debian-style example)

Use a non-root user and a new directory. Python 3.11+ and local Chromium are recommended. Install Python venv support, Chromium and system fonts (e.g. Liberation fonts) via your distribution.

```sh
python3 -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
cp examples/runtime.env .env
. ./.env
python tools/setup.py
python tools/sync.py
python -m uvicorn --app-dir app server:app --host 127.0.0.1 --port 8080 --no-access-log --no-proxy-headers
```

The setup script creates fresh local data, a random admin password, a neutral artwork pack and placeholder guest/shopping images. It does not overwrite an existing file. For the real artwork, install the release theme packs afterwards ([docs/THEMES.md](docs/THEMES.md)). Read the password **locally** from `data/private/admin-password`; sign in as `admin` at `http://127.0.0.1:8080/` and open `/settings/` for configuration. The dashboard preview contains sample values labeled Demo household. Setup, rendering, and the server do not require real integration credentials. The supplied demo data is static; edit `data/dashboard.json` to change it.

Set `demo_mode` to false, replace the fictional location, clear example weather/list/events and configure your integrations before using live data. In particular, the example weather values are not a forecast and should never be treated as up-to-date weather.

To test from a display, set `PAPERHOME_DISPLAY_IPS` to the display's exact LAN IP, set the correct time zone and coordinates in your local `.env`, source the same environment before **all** processes, then bind the backend to its trusted LAN interface. Restrict access with your firewall. The device can use port 8080 for both image and diagnostic endpoints. Configure the companion application with both ports set to 8080. On the client select its own signed WGT and follow its deployment instructions.

## Configuration

Site settings are read from, highest priority first: `PAPERHOME_*` environment variables (`examples/runtime.env`), `data/private/installation.local.json`, then `examples/installation.example.json`. Copy the example to `data/private/installation.local.json` for a real installation; `data/` is ignored by Git.

| Key | Purpose |
| --- | --- |
| `display`, `second_display`, `network` | Display IPs allowed to fetch images and send diagnostics; they must be inside `network`. |
| `guest_network` | Optional subnet allowed to open guest images 3 and 4 without signing in. Empty by default. |
| `coordinates`, `timezone` | Solar schedule and local time (`timezone` comes from `shopping/public.local.json` when present). |
| `owners`, `location`, `dashboard`, `local_shop`, `public_shop` | Calendar owner labels, place name and service origins. |
| `local_feeds`, `local_region_label`, `guest_defaults` | Optional local news feeds (`{"Label": "https://..."}`), their headline label, and defaults for unsaved guest settings. |
| `scene_aliases` | Optional mapping of guest scene names saved by older versions to current names. |
| `tides` | Optional NOAA tide panel: `{"station": "...", "title": "...", "name": "...", "area": "...", "link": "https://..."}`. Omitted when absent. |
| `admin_password_file`, `shop_access`, `shop_db` | Optional paths to the settings password, the guest shop access file and the shop database. Defaults live under `data/private/`; the env vars `PAPERHOME_ADMIN_PASSWORD_FILE`, `SHOP_ACCESS` and `SHOP_DB` win when set. The shop service reads `shop_access` and `shop_db` from its own `public.local.json`. |
| `wikimedia_user_agent` | Contact User-Agent for the daily photo fetch (or env `PAPERHOME_WIKIMEDIA_USER_AGENT`); the fetch refuses to run without one. |
| `default_theme` | Theme used when no saved theme preference applies. Defaults to `vintage-california` when that pack is installed, else `demo-coast` (see [docs/THEMES.md](docs/THEMES.md)). |
| `suite_place` | Footer label on the guest suite screens. Defaults to `location`. |

Optional files in `data/private/`: `favorites.json` (edited in Settings), `dining-extra.json` (extra static dining rows) and `dining_source.py` (a module with `nearby()` returning extra rows, run at most daily). Only install code you trust there.

## File and protocol overview

| Path | Purpose |
| --- | --- |
| `app/server.py` | ASGI application, image/diagnostic endpoints, settings |
| `app/render.py` | Shared render lock, image publishing |
| `app/render_v011a.py` | Chromium renderer, calendar and editorial context |
| `app/solar_plan.py` | Time-zone-aware fixed/solar wake targets and artwork lead |
| `templates/` | Original dashboard/guest layout templates, generalized labels |
| `themes/` | Theme manifests; setup creates the demo art |
| `shopping/` | Optional separate, stay-scoped guest list application |
| `tools/setup.py` | Non-destructive local demo initialization |
| `tools/sync.py` | HA/calendar sync and render with shared lock |
| `tools/install_themes.py`, `tools/build_theme_packs.py` | Install the release theme packs; build them from lossless WebP or PNG masters |

The seven fonts in `assets/fonts` (Allura, Atkinson Hyperlegible Next, Bitter, Inter, Manrope, Source Sans 3, Source Serif 4) are included under the SIL Open Font License 1.1; each has its license beside it. The [2.7.0 release](https://github.com/markdinh/paperhome-server/releases/tag/v2.7.0) includes 14 free AI-generated artwork packs with 56 full-color scenes. Upgrade the server before installing four-scene packs. You can install them with `tools/install_themes.py` or the theme importer in Settings ([docs/THEMES.md](docs/THEMES.md)). A theme ZIP contains `theme.json` and `artwork/sunny`, `foggy`, `rainy` and `night` as WebP or PNG. Use lossless WebP for new artwork. Existing packs with secondary illustrations remain supported.

## Connect optional integrations

**Google Calendar:** Create your own Google OAuth client and grant read-only Calendar access. The retained localhost OAuth redirect is `http://localhost:18080/settings/google/callback`. Use a local SSH tunnel from your computer, e.g. `ssh -L 18080:127.0.0.1:8080 user@server`, then open `http://localhost:18080/settings/`. Register the exact callback URI in your OAuth client. Enter credentials in the authenticated Settings UI. Calendar labels Person A, Person B and Shared are generic categories rather than actual names.

**Home Assistant:** Use Settings to configure your own HA URL, token, weather entity and grocery entities. Tokens and selected calendars are stored locally in the private settings database; remove or secure those values before any backup/share. HA sync safely skips when unconfigured.

**Guest mode:** Demo access uses placeholder Wi-Fi and no guest names. If adding real guest contact or Wi-Fi information, store `suite.json` and `suite.png` only in `data/private`. Guest output may contain these details. Guest news is disabled by default. A local RSS URL may be set via the environment and then enabled in Settings. Dining is a curated local list; no built-in regional scraping or personal URLs remain.

**Optional guest shopping:** The existing stay-scoped API is preserved in `shopping/list_app.py`. Use a separately restricted service account and separate directory/database permissions before deploying; the dashboard settings/database must be inaccessible to the shopping service. Set `shop_access`/`shop_db` (or env `SHOP_ACCESS`, `SHOP_DB`), `PAPERHOME_SHOP_LOCAL_URL` and (if appropriate) the public HTTPS URL and cookie host. The preview defaults to local-only isolated storage; the original production service accounts, reverse proxy and deploy units are not included. Do not expose this optional feature publicly without a separate deployment/security review.

**Optional daily photo:** Only run `python app/daily_photo.py` if you configure an appropriate Wikimedia API User-Agent with contact information. Preserve the attribution/license and modified-image notice; no downloaded photos are bundled.

## Scheduling and endpoints

Run `tools/sync.py` periodically using your scheduler, e.g. at each hour and ten minutes before configured display wake times. All commands must share the same local environment and working paths. The server default wake slots are 06:10, 12:10, 18:10 in the configured time zone. The solar calculation uses configured coordinates; UTC and 0°, 0° are neutral demo defaults, not the owner's location. Configure time zone and coordinates for your installation. High-latitude solar behavior may require a fixed schedule.

- GET/HEAD `/display/selected.png`: image, with Date, no-store and optional `X-PaperHome-Wakes` schedule on query `schedule=1`.
- GET `/diagnostic` (legacy, one event per request; answers 200) and POST `/diagnostic-batch` (JSON array of 1–24 timestamped lines; answers 204): accepted only from configured displays; no storage by default. To enable local monitor history set `PAPERHOME_STORE_DIAGNOSTICS=1`, restrict access, and configure log rotation. Production installs can instead use `deploy/panel_host.py` on a separate port.
- GET/POST `/display/manual`: allowed display IP only, disabled by default; settings can enable a rate-limited token challenge and shared render lock.
- GET `/health`: readiness signal only.
- Admin preview and Settings require Basic authentication.

## Privacy and security

The Tizen client uses plain HTTP; treat display traffic as private and limit it to a trusted, isolated LAN. Never port-forward the service. Only explicitly configured display IPs or authenticated admin requests can retrieve dashboard images. An IP allowlist is not cryptographic device authentication. Do not put this server behind a shared proxy, enable trusting arbitrary forwarded headers, or expose it to the internet. Admin Basic authentication must be protected by a local SSH tunnel or correctly terminated TLS. The recommended command turns off access logging to avoid retaining URL query parameters and disables proxy headers. Diagnostics may contain private device/time information. Runtime data is ignored by Git, not encrypted by the app. Review every staged file before committing.

## Validation

```sh
PYTHONPATH=app python -m unittest discover -s tests -v
python tools/sync.py
```

Use a new demo directory (after `tools/setup.py`) for validation, not a production installation. The tests cover access control, configuration, diagnostics, manual refresh, monitor statistics, guest and shopping flows, scheduling and template parsing; Full rendering requires Chromium and the dependencies above. Actual Tizen firmware, hardware power management, OAuth, Home Assistant, live feeds, and the guest shopping deployment require separate integration testing. `deploy/` contains example systemd units, cron entries, logrotate policy and install helpers for an installation under `/opt/paperhome`; review paths, accounts and addresses before using them.

MIT license. The fonts keep their SIL Open Font License; the theme artwork packs are free to use (see `NOTICE.txt` in each). Third-party SDKs and services retain their own terms.
