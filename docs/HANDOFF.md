# Handoff — PaperHome Server

Last updated: 2026-12-28 by Claude Code, taking over from an OpenAI Codex session that hit its usage limit. Household-specific details are in the private `HANDOFF-private.md`, never here.

Legend: **[verified]** checked in this repo · **[reported]** from the Codex session or maintainer notes, not re-checked.

## Current state

| Item | State |
|---|---|
| This checkout | `main` at `306f479` "Initial sanitized server source preview" (= `origin/main`). Docs were added untracked. No code changes. [verified] |
| Public version | `0.1.0-preview`, based on server 2.4.0 [verified README] |
| Production version | **2.5.0**, deployed 2026-12-28 from the private repo [reported] |
| Push | Disabled locally (`file:///dev/null`) [verified] |

## Done (Dec 2026) [reported]

- **2.4.0 → 2.5.0 (private, deployed):** editable display names, combined two-panel Display Monitor, battery comparisons and recharge projections, clock drift and refresh reliability statistics, image previews, server resource and rendering-efficiency stats, data-source reliability and notification history, batched diagnostic ingestion, per-panel package routing (stable/trial/recovery).
- **Phase 4 efficiency audit (read-only):** The server is healthy, and memory is the constraint (render peak around 530 MB median, around 850 MB max on 1 GB). The audit found about 24 main and 19 guest render cycles a day against about 3 downloads per panel. The shopping-list sync problem it flagged was fixed later that day.
- **Security and privacy audit:** A preliminary screen found no tokens, keys or credential files in either public repo. The private histories do contain site details. The full audit checklist is still open (see the roadmap).
- **Unified-codebase migration prep:** Both original repos were backed up and verified, these public clones were made, the private workspace was created, and file-by-file migration plans were written. Codex stopped here, before any code changes.

## In progress / next steps

1. **Unified codebase migration** (the maintainer must ask to resume):
   1. Recheck drift. Create a local branch from `origin/main`.
   2. For the files where production differs from the private Mac copy, compare both before porting. Don't assume either is newer.
   3. Port the 2.5.0 features module by module (see `ARCHITECTURE.md` §4). Merge `installation.py` into `runtime.py`, keep public access checks, and keep the synthetic demo working.
   4. Port the tests with synthetic fixtures. Add an automated privacy check.
   5. Update README and examples, plus parameterized `deploy/` examples.
   6. Run clean-demo and private household render comparisons in all orientations and editions.
   7. Propose local commits for review. Don't push or deploy.
2. **Full security and privacy audit:** settings auth, display image access, guest shopping access and expiry, Git history, packaged artifacts and artwork metadata.
3. **Phase 4 rendering efficiency** (after the migration): log render duration, peak memory and trigger; show stale-data warnings in the Monitor; separate sync from rendering; drop hourly renders in favor of about 3 editions a day; reuse the noon render on the Samsung maintenance wake; render guest images only when needed; add HA monitoring sensors. Target: 80–90% fewer routine renders (an estimate).

## Known issues [reported]

- Production files have drifted from the private Mac repo, so they need reconciling before migration merges.
- Intermittent weather sync failures (Dec 25–27). The cached fallback works, but staleness isn't visible.
- The Samsung midday maintenance wake is classified as manual by the client, which can trigger an extra full render.
- Guest images are re-rendered on every manual wake even when no panel shows the guest layout.
- Public demo: forecast shows zero days in the example data. Synthetic forecast fixtures are needed.

## Rollback [reported]

- The originals are untouched, and verified snapshots exist in the private workspace (`backups/20261228-2255`, with `verify.py`).
- The production server has a rollback snapshot from the 2.5.0 deploy. The procedure is in the private release notes.
