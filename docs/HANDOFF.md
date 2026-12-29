# Handoff — PaperHome Server

Last updated: 2026-12-29 by Claude Code, after merging server 2.5.0 into this codebase. It picks up from an OpenAI Codex session that hit its usage limit on 2026-12-28. Household-specific details (addresses, feeds, cutover values) are in the private `HANDOFF-private.md`, never here.

Legend: **[verified]** checked in this repo · **[reported]** from the Codex session or maintainer notes, not re-checked.

## Current state

| Item | State |
|---|---|
| This checkout | Local branch `migration/unified-codebase`: handoff docs plus the 2.5.0 merge. Not pushed. [verified] |
| Version in this branch | **2.5.0** [verified `VERSION`] |
| Production | **This branch's code** (commit `49c8efa`) since the 2026-12-29 00:45 cutover, with household settings in config files. A rollback snapshot is on the server; details in the private notes. [verified] |
| Push | Disabled locally (`file:///dev/null`) [verified] |

## Done

- **Dec 2026 [reported]:** 2.4.0 → 2.5.0 in the private tree and deployed (combined Display Monitor, battery, drift and reliability statistics, efficiency stats, batched diagnostics, per-panel package routing). Phase 4 efficiency audit. Preliminary privacy screen. Migration prep with verified backups.
- **2026-12-29 merge [verified]:**
  - The live production code was compared with the private Mac copy. All 31 differing files differ only in hard-coded site values (time zone, coordinates, addresses, domain, names, `/opt` paths), so the Mac 2.5.0 tree was the correct source.
  - 2.5.0 was merged with a 3-way merge per file (base: private 2.4.0; sides: public sanitization and private 2.5.0). Public hardening was kept: display-IP or admin auth on images and diagnostics, API docs off, admin-password checks, `sys.executable`, manual refresh off unless a display is configured.
  - One config module (`runtime.py`). Household-specific content moved to config: local feeds, headline label, guest defaults, scene aliases, tide station, dining source plugin, guest network.
  - The private-only modules, templates, tests and `deploy/` examples were added. Tests were made time-zone and household independent. New tests cover diagnostics and config hooks.
  - Diagnostics: `GET /diagnostic` now answers **200**, because client 0.4.19 drains only on 200 or 404. `POST /diagnostic-batch` was added.
  - Results: 84 tests pass (1 skipped) in a clean demo, and the demo renders all four images. With household config, all four images are **pixel-identical** to the private 2.5.0 output from the same data.
- **2026-12-29 cutover Phase 0 [verified]:** `admin_password_file`, `shop_access`, `shop_db`, `wikimedia_user_agent` and `default_theme` can now be set in `installation.local.json` (the shop reads `shop_access`/`shop_db` from its `public.local.json`); env vars still win. So the cutover needs no systemd or cron changes. 87 tests pass (1 skipped); the household render is still pixel-identical. A deploy bundle with a SHA-256 manifest was built in the private workspace from commit `eb7c781`. Nothing was changed on the server.
- **2026-12-29 cutover Phase 1 [verified]:** staged on the production server next to the live app (live services and output untouched). With the production venv, 87 tests pass. Rendering the live code and this branch from the same data snapshot gave **pixel-identical** images on all four displays, after adding the optional `suite_place` setting (commit `49c8efa`) for a footer label the old template had hard-coded. A staging dashboard smoke test passed. Intended differences from the live app: `/docs` is off, and display images and diagnostics refuse non-display clients without an admin login.
- **2026-12-29 cutover Phase 2 [verified]:** production switched to this code at 00:45 under the render lock, after a rollback snapshot. Services restarted cleanly. Health, settings auth, image access rules and the shop all checked out, and a full live render published all four images.

## Next steps

1. **Maintainer review** of the local commits on this branch.
2. **Cutover Phase 3 verification**: hourly sync, display fetches at the next wakes, daily photo, settings login in a browser, guest shop link. Formerly: install the household config files and deploy the bundle (built from this branch) with a rollback snapshot, verify `/health`, settings, image delivery to both displays, both diagnostic paths and a full render.
3. **Publish** (push, README and repo description, release notes). Maintainer approval only.
4. **Full security and privacy audit:** settings auth, display image access, guest shopping access and expiry, Git history, packaged artifacts and artwork metadata.
5. **Phase 4 rendering efficiency** (after cutover): log render duration, peak memory and trigger; show stale-data warnings; separate sync from rendering; drop hourly renders in favor of about 3 editions a day; reuse the noon render on the Samsung maintenance wake; render guest images only when needed; HA monitoring sensors.

## Deferred

- **Docker Compose deployment** (deferred by the maintainer, 2026-12-29). Start as an optional install path for other users; keep the production install unchanged until the Docker path has proven itself. Estimate: 1–2 days for the image, Compose file and docs, plus half a day to a day to move a production install with a pixel A/B check. Outline: `dashboard` (8080, Playwright base image), `tizen-host` (8088) and `shop` (8091) on slim Python images, a `scheduler` container for the sync, solar, photo, layout-review, reliability and retention jobs, and `guest-refresh`; shared volumes for private data, the shop database, logs (the diagnostics decoder reads the 8088 access log) and the render lock; secrets as mounted files. Risks: display access and guest-network checks rely on client IPs, which Docker Desktop rewrites (use host networking); running Docker inside an LXC needs nesting; a different base image can change fonts and renders; the Chromium image is about 1.5–2 GB and needs extra shared memory.

## Known issues

- [reported] Intermittent weather sync failures (Dec 25–27). The cached fallback works, but staleness isn't prominent.
- [reported] The Samsung midday maintenance wake is classified as manual by the client, which can trigger an extra render.
- [reported] Guest images are re-rendered on every manual wake even when no panel shows them.
- [verified] `deploy/` assumes `/opt/paperhome`, `paperhome` accounts and systemd. Review before use elsewhere.
- [verified] Font binaries and theme artwork aren't in the repo. Renders fall back to Liberation fonts and the demo theme.

## Rollback

- This work is on a local branch. `main` still equals `origin/main`.
- The private originals are untouched, and verified snapshots exist in the private workspace (`backups/20261228-2255`).
- Production is unchanged by this work. Its 2.5.0 deploy has its own rollback snapshot [reported].
