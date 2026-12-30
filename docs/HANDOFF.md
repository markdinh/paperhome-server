# PaperHome Server handoff

Reviewed 2026-12-29 Pacific. Start with [shared instructions](../AGENTS.md), then [architecture](ARCHITECTURE.md) and [development](DEVELOPMENT.md).

## Current release: 2.7.0

**Verified** — [Server 2.7.0](https://github.com/markdinh/paperhome-server/releases/tag/v2.7.0) is published (tag on `5b60146`) with 14 theme packs and `SHA256SUMS`. Every pack holds `theme.json`, `NOTICE.txt` and four lossless WebP scenes (sunny, foggy, rainy, night) with no metadata chunks. A public download of all assets matched the checksums.

**Verified** — Five new themes: Art Deco, Desert Modern, Japanese Countryside, Modern Abstract and National Parks. The original nine were rebuilt losslessly from their PNG masters; secondary illustrations stay in the private archive. The importer validates WebP and strips metadata without re-encoding. The renderer no longer carries the pre-theme asset code. Older packs with `botanical` and no `night` remain valid.

**Verified** — 122 tests passed in a clean synthetic demo (Python 3.12, local Chrome) and on a Linux server venv. A fresh demo installed all 14 packs. A fixed-time demo produced byte-identical layouts between 2.6.0 and 2.7.0 with software-rendered Chrome.

**Reported** — The maintainer's installation runs 2.7.0 with all 14 packs (deployed 2026-12-29 after a snapshot). A forced render published all four images; all 56 scenes load. The first themed morning render on the panels is still to be checked.

**Compatibility** — Upgrade the server before installing four-scene packs. Server 2.6.0 still needs the [2.6.0 packs](https://github.com/markdinh/paperhome-server/releases/tag/v2.6.0).

## Verified at review

- Migration is complete. GitHub `main` and the `v2.7.0` tag point at `5b60146`. Cached remote-tracking refs and a local `main` can lag; check with `git ls-remote` before starting work. Do not replay the migration.
- 2.5.0 introduced the combined monitor, names, battery and drift views, caching evidence and diagnostics compatibility. 2.6.0 added framing and feed safeguards, package-host CORS restrictions, service hardening examples, guest render gating, a stale-weather label, photo retry limits and the first [theme packs](THEMES.md). 2.7.0 added four-scene lossless packs and five themes.
- Companion client 0.4.20 reported successful updates and three future wake pairs on both panels. Device work belongs in the client repository.

## Reported history

The 2.5.0 cutover followed a staged comparison of all four household images. Earlier work reconciled the 31 site-specific differences noted during preparation. Keep private originals and backups as historical references. Earlier rollback paths may have been retired.

## Pending and known issues

1. Observe normal 2.7.0 operation, starting with the first themed morning render, before changing render policy. Compare render batches with actual downloads. Check idle guest skips, activation at arrival, weather older than three hours and daily photo fallback.
2. Samsung maintenance can enter the manual path. The client backlog proposes moving daily maintenance about 23 h 59 min ahead on each successful refresh. Coordinate with the client before changing noon scheduling. Removing that wake could remove the midday update. No scheduling change is approved by this handoff.
3. Continue the masked archive and battery review. A cached preview cannot establish what physically appeared. Avoid extra wakes for visual tests.
4. Keep Docker Compose, advanced calibration and Design Studio/MCP deferred. Revisit private operational security items from the maintainer backlog separately.

## Recovery

Use the current private deployment record to identify a verified snapshot. Preserve data, settings and separately installed artwork. Follow [the deployment checks](DEVELOPMENT.md) and obtain approval before any rollback. A release tag alone does not restore the installation.
