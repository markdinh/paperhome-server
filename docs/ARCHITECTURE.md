# Architecture — PaperHome Server

**Verified** describes source at Server 2.7.0. **Reported** identifies deployment history or prior measurements. **Planned** describes unimplemented work.

## 1. System overview

```text
 Data sources                 PaperHome Server (one Linux host)                   Displays
 ────────────                 ─────────────────────────────────                   ────────
 Home Assistant ──┐   tools/sync.py ─► data/*.json ─► render lock ─► Chromium ─► output/*.png
 Google Calendar ─┤        (scheduled)                (render.py)   (Playwright)       │
 Weather / feeds ─┘                                                                    ▼
                         app/server.py  (FastAPI, port 8080) ◄── GET /display/selected.png ── Tizen app
                           • /settings (Basic auth)            ◄── GET or batched POST ──────  (PaperHome)
                           • /display/manual (token)           ◄── GET/POST /display/manual ─
                         shopping/list_app.py (optional, separate service + account)
```

- **[verified]** The dashboard app is `app/server.py`, served by Uvicorn. Routes in this tree include `/`, `/settings/api/display-layout`, `/display/selected.png` (GET/HEAD), `/display/{filename}`, `/diagnostic` and `/health`. Manual refresh and the monitor are implemented in `app/manual_refresh.py`, `app/health.py`, `app/display_monitor.py` and `app/monitor_overview.py`.
- **[verified]** Rendering: `tools/sync.py` syncs Home Assistant and calendar data, then calls the renderer under a shared lock (`app/render.py`). `app/render_v011a.py` drives Chromium through Playwright to produce portrait 1440×2560 and landscape 2560×1440 PNGs, for both the main and guest layouts.
- **[verified]** Wake planning: `app/solar_plan.py` computes time-zone-aware fixed or solar wake targets. The image response can include an `X-PaperHome-Wakes` header (`?schedule=1`) that the Tizen client uses as its wake plan.
- **[verified]** Configuration: `app/runtime.py` is the single source of site settings (`SITE`), paths and access checks. Values come from `PAPERHOME_*` environment variables, then `data/private/installation.local.json`, then `examples/installation.example.json`. `app/installation.py` is a compatibility shim. Secrets and settings live under `data/private/`, which is ignored by Git. Display images allow configured display addresses or admin authentication. Only the two guest outputs can opt into `guest_network`. Diagnostic ingestion checks the display allowlist.
- **[verified]** Household-specific content is configuration, not code: local news feeds, guest defaults, scene-name aliases, the tide station and the dining source plugin (see README *Configuration*).
- **[verified]** Guest shopping (`shopping/`) is a separate FastAPI app with its own SQLite DB and access file, intended to run as a separate Unix account.

## 2. Service boundaries

| Component | Responsibility |
|---|---|
| Dashboard, typically 8080 | Settings, on-demand monitor, image delivery, manual refresh, legacy GET and batched POST diagnostics |
| Package host, typically 8088 | Signed widget and deployment metadata. The example service runs a static server. `deploy/panel_host.py` is a separate choice for per-panel routing and batch handling. |
| Optional shop, typically 8091 | Stay-scoped guest lists, separate access file, account and database |
| Scheduled workers | Data synchronization, solar preparation, photo selection, retries, retention and guest refreshes |

**Verified in source.** The selected PNG is determined by the configured panel layout. Outputs 1 and 2 are main portrait and landscape. Outputs 3 and 4 are guest landscape and portrait. The landscape panel may receive rotated bytes while the browser preview stays upright. A generated file, a successful download, a browser paint and physical e-paper refresh are separate observations.

## 3. Architectural decisions

- **One canonical repository per component.** Keep portable source and synthetic fixtures in Git. Provision credentials, guest data, local settings and signed packages separately. The server can evolve independently of firmware.
- **Serialize Chromium work.** The outer sync lock coordinates data pulls. The render lock protects publication on memory-constrained hosts. Publish completed images atomically. The monitor reads existing logs on demand and never polls a panel.
- **Keep rendering and waking independent.** `solar_plan.py` selects wake targets. `efficiency.py` handles preparation and data-only work. The client owns wake registration. Samsung maintenance is a separate firmware event.
- **Avoid unnecessary guest work.** `render.py` normally includes guest images when missing, during a stay or with a guest layout assigned. An explicit `PAPERHOME_MAIN_ONLY` overrides that decision. Guest edits also have a separate batched refresh path.
- **Preserve older clients.** `GET /diagnostic` returns 200 and `POST /diagnostic-batch` returns 204 on acceptance. Confirm the actual host and decoder in each installation. Static download hosting alone does not provide the monitor pipeline.
- **Keep demo rendering independent of feeds.** Setup supplies fictional content and neutral art. Seven OFL fonts ship in source. Fourteen four-scene lossless WebP packs are separate release assets with checksums. On a fresh install Vintage California is the default if installed, with demo art as fallback. See [Themes](THEMES.md).
- **Protect private displays.** Keep device HTTP on a trusted network, use a protected admin connection and preserve the real client address for allowlists. Never expose admin, manual refresh or diagnostics through a guest route.

## 4. History

The original public preview was based on 2.4.0. The 2.5.0 migration combined that portable base with later private development. The prior four-image comparison was reported for 2.5.0. See [Handoff](HANDOFF.md) for current evidence and limitations.
