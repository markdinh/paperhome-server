# Architecture — PaperHome Server

Status legend: **[verified]** means checked against this repository's source (2026-12-28, updated 2026-12-29 after the 2.5.0 merge). **[reported]** comes from maintainer notes or earlier agent sessions and hasn't been re-checked here. **[planned]** is a decision that isn't implemented yet.

## 1. System overview

```text
 Data sources                 PaperHome Server (one Linux host)                   Displays
 ────────────                 ─────────────────────────────────                   ────────
 Home Assistant ──┐   tools/sync.py ─► data/*.json ─► render lock ─► Chromium ─► output/*.png
 Google Calendar ─┤        (scheduled)                (render.py)   (Playwright)       │
 Weather / feeds ─┘                                                                    ▼
                         app/server.py  (FastAPI, port 8080) ◄── GET /display/selected.png ── Tizen app
                           • /settings (Basic auth)            ◄── GET /diagnostic ──────────  (PaperHome)
                           • /display/manual (token)           ◄── GET/POST /display/manual ─
                         shopping/list_app.py (optional, separate service + account)
```

- **[verified]** The dashboard app is `app/server.py`, served by Uvicorn. Routes in this tree include `/`, `/settings/api/display-layout`, `/display/selected.png` (GET/HEAD), `/display/{filename}`, `/diagnostic` and `/health`. Manual refresh and the monitor are implemented in `app/manual_refresh.py` and `app/display_monitor.py`.
- **[verified]** Rendering: `tools/sync.py` syncs Home Assistant and calendar data, then calls the renderer under a shared lock (`app/render.py`). `app/render_v011a.py` drives Chromium through Playwright to produce portrait 1440×2560 and landscape 2560×1440 PNGs, for both the main and guest layouts.
- **[verified]** Wake planning: `app/solar_plan.py` computes time-zone-aware fixed or solar wake targets. The image response can include an `X-PaperHome-Wakes` header (`?schedule=1`) that the Tizen client uses as its wake plan.
- **[verified]** Configuration: `app/runtime.py` is the single source of site settings (`SITE`), paths and access checks. Values come from `PAPERHOME_*` environment variables, then `data/private/installation.local.json`, then `examples/installation.example.json`. `app/installation.py` is a compatibility shim. Secrets and settings live under `data/private/`, which is ignored by Git. Display images and diagnostics are limited to configured display IPs or authenticated admins; guest images can optionally be opened from `guest_network`.
- **[verified]** Household-specific content is configuration, not code: local news feeds, guest defaults, scene-name aliases, the tide station and the dining source plugin (see README *Configuration*).
- **[verified]** Guest shopping (`shopping/`) is a separate FastAPI app with its own SQLite DB and access file, intended to run as a separate Unix account.

## 2. Production deployment shape [reported]

The maintainer's production installation runs in a small Linux container (2 vCPU, 1 GB RAM in the Phase 4 audit) with several systemd units:

| Unit (production name) | Role |
|---|---|
| `paperhome.service` | Dashboard app, Uvicorn on 8080 |
| `paperhome-sync.timer` | Periodic `sync.py` (hourly, plus solar lead renders) |
| `paperhome-tizen.service` | Static HTTP host on 8088 for signed Tizen packages (WGT + `sssp_config.xml`) and raw request log |
| `paperhome-diagnostics@<display>.service` | Per-display decoder that turns the raw request log into diagnostic history for the monitor |
| `paperhome-shop.service` | Guest shopping app on 8091, separate account and venv, exposed only through a tunnel |
| `paperhome-guest-refresh.service` | Batched guest re-render after shopping edits (five-minute batching) |

**[verified]** These unit files and install helpers are now in `deploy/` as examples for an `/opt/paperhome` layout (no addresses or display identities). `deploy/panel_host.py` paths can be set with `PAPERHOME_PANEL_*` variables. **[reported]** Production still runs the pre-migration 2.5.0 files with hard-coded site values until the cutover in `HANDOFF.md`.

## 3. Key decisions

| # | Decision | Why | Status |
|---|---|---|---|
| D1 | **One public codebase per project. Household configuration stays outside the repo.** | Keeping separate private and public trees meant re-sanitizing for every release. | Decided 2026-12-28. Code merged 2026-12-29 (local branch). Production cutover pending. |
| D2 | **Server and Tizen client stay separate repositories.** | They have different toolchains (Python/Linux vs Tizen signing) and release cadences. | [verified] in place |
| D3 | **Render on the server. The display only downloads a PNG.** | Battery-powered e-paper. Keeping the client minimal saves power. | [verified] |
| D4 | **One shared render lock.** | On a 1 GB host, one Chromium render peaks around 530–850 MB, so concurrent renders risk swapping or OOM. | [verified] lock exists. Memory figures [reported] from the Phase 4 audit. |
| D5 | **Trusted-LAN, plain-HTTP display protocol with an IP allowlist. Admin uses Basic auth over an SSH tunnel or TLS.** | Tizen client constraints. Never port-forward. | [verified] (README, `runtime.py`) |
| D6 | **Backward-compatible protocol.** Legacy per-message diagnostics keep working alongside batched diagnostics. | Displays update on their own schedule, and older app versions stay deployed. | [verified] `GET /diagnostic` (200) and `POST /diagnostic-batch` (204) in `server.py`, tested. Client 0.4.19 drains legacy messages only on 200 or 404. |
| D7 | **Synthetic demo is first-class.** `tools/setup.py` creates a fictional household, neutral art and a random admin password. | You can test without real credentials, and it guards against leaks. | [verified] |
| D8 | **Artwork and font binaries aren't redistributed** unless their rights are clear. Themes can be imported through Settings. | Licensing | [verified] `.gitignore` excludes them |
| D9 | **Rendering efficiency (Phase 4):** move toward a few scheduled "editions" per day, on-demand manual renders, and guest renders only when needed. Separate data sync from rendering. | The audit found about 24 main and 19 guest render cycles a day against about 3 display downloads per panel. | [planned] Phase 4 roadmap, not implemented |

## 4. Version lineage

| Line | Version | Where |
|---|---|---|
| Published (`origin/main`) | `0.1.0-preview` based on server 2.4.0 | GitHub, 1 commit |
| This branch (`migration/unified-codebase`) | **2.5.0**, merged from the private tree with public hardening kept | Local only [verified] |
| Production | 2.5.0, pre-migration files with hard-coded site values | Deployed 2026-12-28 [reported] |

**[verified 2026-12-29]** With the household's private config, this branch renders all four images pixel-identical to the private 2.5.0 code from the same data copy.
