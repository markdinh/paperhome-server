# Handoff — PaperHome Server

Last updated: 2026-12-29 by Claude Code, during the 2.6.0 work. It picks up from an OpenAI Codex session that hit its usage limit on 2026-12-28. Household-specific details (addresses, feeds, cutover values) are in the private `HANDOFF-private.md`, never here.

Legend: **[verified]** checked in this repo · **[reported]** from the Codex session or maintainer notes, not re-checked.

## Current state

| Item | State |
|---|---|
| This checkout | Branch `migration/unified-codebase`; `main` on GitHub matches it up to `252701b`. Later commits are local until the maintainer approves a push. [verified] |
| Version in this branch | **2.6.0** in progress (`VERSION`): hardening, Phase 4 fixes, fonts and WebP theme packs [verified] |
| Production | 2.5.0 from this codebase since the 2026-12-29 cutover; the dining fix and later commits deploy with 2.6.0; both displays on the public client 0.4.19. Rollback details are in the private notes. [verified] |
| Push | Disabled locally (`file:///dev/null`); pushes go to the GitHub URL explicitly, with maintainer approval [verified] |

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

- **2026-12-29 after cutover [verified]:** Phase 3 checks passed (sunrise wake, noon and sunset updates, daily photo, guest shop, settings login). Display images and diagnostics need a display IP or an admin login (`guest_network` empty). Public repos rescanned for private details; the dining heading now comes from config.
- **2.6.0 work [verified, local]:** admin pages refuse framing; the package host sends CORS only to displays; feed fetches are size-capped and refuse cross-host redirects; pinned requirements; systemd hardening drop-in. Phase 4: guest images render only when a stay is active or a display uses a guest layout; weather older than 3 hours shows "Weather as of …"; the hourly photo search retries once a day. Fonts are in the repo; theme artwork ships as WebP release packs ([THEMES.md](THEMES.md)) with Vintage California as the new-install default. 117 tests pass.

## Next steps

1. **Release 2.6.0** (maintainer approval for each step): rollback snapshot, deploy, check renders under the systemd hardening drop-in, push, then a GitHub release with the nine theme packs and `SHA256SUMS` attached.
2. Watch the first days of 2.6.0: guest renders skipped when idle, stale-weather label, render metrics.
3. Remove the staged display rollback and old panel backup on the server after a few clean days.

## Deferred

- **Docker Compose deployment** (deferred by the maintainer, 2026-12-29). Start as an optional install path for other users; keep the production install unchanged until the Docker path has proven itself. Estimate: 1–2 days for the image, Compose file and docs, plus half a day to a day to move a production install with a pixel A/B check. Outline: `dashboard` (8080, Playwright base image), `tizen-host` (8088) and `shop` (8091) on slim Python images, a `scheduler` container for the sync, solar, photo, layout-review, reliability and retention jobs, and `guest-refresh`; shared volumes for private data, the shop database, logs (the diagnostics decoder reads the 8088 access log) and the render lock; secrets as mounted files. Risks: display access and guest-network checks rely on client IPs, which Docker Desktop rewrites (use host networking); running Docker inside an LXC needs nesting; a different base image can change fonts and renders; the Chromium image is about 1.5–2 GB and needs extra shared memory.

## Known issues

- [reported] The Samsung midday maintenance wake counts as a manual wake on the client, which can cause one extra render. Left as is by design.
- [verified] `deploy/` assumes `/opt/paperhome`, `paperhome` accounts and systemd. Review before use elsewhere.

## Rollback

- Each deploy takes a snapshot of the server's app folder first; the private notes record where and how to restore it.
- The private originals are untouched and snapshotted in the private workspace.
- The original PNG artwork is archived with checksums in the private workspace; WebP packs are rebuilt from it with `tools/build_theme_packs.py`.
