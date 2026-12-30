# AGENTS.md — PaperHome Server

These are shared instructions for any coding agent working in this repository, including OpenAI Codex and Claude Code. Claude Code reaches this file through `CLAUDE.md`. Keep this file safe to publish: no personal values, addresses, hostnames, panel names or credentials.

## What this repository is

PaperHome Server is a self-hosted FastAPI + Jinja2 + Playwright/Chromium + Pillow service. It renders dashboard PNGs for Samsung E-Paper displays and serves them to the companion Tizen app, [PaperHome](https://github.com/markdinh/paperhome). See `docs/ARCHITECTURE.md`.

This is the canonical source tree. The migration is complete. Preserve local edits and use this repository for continued work. The historical private copy remains read-only.

## Read first, every session

1. `docs/HANDOFF.md` covers current state, open work and known issues.
2. `git status` and `git log --oneline -10` show what changed since the handoff. The other agent may have worked since.
3. Consult the latest private handoff and build list if available. Keep installation details there. Earlier migration checkpoints are historical context only.
4. Compare local commits with release information. Remote-tracking refs can be stale. Never reset a worktree or change push settings to reconcile a discrepancy.
5. Follow [Development](docs/DEVELOPMENT.md) for tests, release gates and MCP. No connector is required. Queue ideas by default and batch related work.

## Hard rules

- **No outward actions without an explicit request in the current conversation.** That means no `git push`, no deployment to the production server, no GitHub releases, issues or PR comments, and nothing that wakes, reinstalls or reconfigures a display. Approval for one action doesn't carry over to the next. The local `origin` push URL is intentionally set to `file:///dev/null`. Don't change it.
- **Never commit private data.** That includes real names, email addresses, phone numbers, guest details, Wi-Fi SSIDs or keys, Home Assistant URLs, tokens and entity IDs, Google OAuth secrets, LAN or VPN addresses, personal domains, coordinates, display IPs, raw logs, rendered output, signed or configured packages, artwork without redistribution rights, operational notes and backups. Put values in the external private configuration (see `docs/DEVELOPMENT.md`), never in source, tests, examples or docs.
- **The private original repositories are read-only references.** Don't modify them, merge their history, or copy their trees or `.git` directories into this repository. Port changes file by file. Use only synthetic data in examples and tests, with fictional households and documentation IP ranges (`192.0.2.0/24`, `198.51.100.0/24`, `203.0.113.0/24`).
- **Don't change application behavior during a documentation-only or migration-prep task.**
- **Keep the server and the Tizen client independent.** Protocol changes must stay backward compatible with deployed clients, including legacy per-message `GET /diagnostic` alongside batched diagnostics.

## Working conventions

- Stage files explicitly (`git add <path>`). Avoid `git add -A` and `git add .`. Before any commit, review `git diff --cached` and run the privacy scan in `docs/DEVELOPMENT.md`.
- Before proposing a release: run a clean demo with no private files present, then compare household output privately (outside this repository).
- Use small commits with clear messages, so it's obvious which agent changed what. Commits stay local until the maintainer asks for a push.
- Run the tests before you say work is done (`docs/DEVELOPMENT.md`). If something couldn't be tested (hardware, OAuth, Home Assistant, live feeds), say so.
- Put new ideas in the backlog by default and batch related changes. Isolate anything affecting wake timing, clock drift or sleep in its own change, with a verified rollback point.
- When you finish a work session, update `docs/HANDOFF.md`: what's done, what's verified, what's next. For maintainers, record anything household-specific in the private handoff notes instead.
- In docs, mark statements as **verified** (you ran or read it) or **reported / assumed** (from notes or another session).

## Where things are

| Path | Purpose |
|---|---|
| `app/` | FastAPI app, renderers, sync, scheduling (`server.py`, `render*.py`, `solar_plan.py`, `runtime.py`) |
| `templates/` | Jinja2 dashboard, guest, settings and monitor templates |
| `themes/` | Theme manifests. Artwork is generated locally or imported, never committed. |
| `shopping/` | Separate, optional guest shopping list service |
| `tools/` | `setup.py` (demo init), `sync.py` (data sync + render) |
| `examples/` | Synthetic `runtime.env` and `dashboard.json` |
| `tests/` | `unittest` suite |
| `docs/` | Architecture, development, handoff, production dependency pins |
