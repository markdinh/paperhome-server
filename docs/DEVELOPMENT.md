# Development — PaperHome Server

Status legend: **[verified]** · **[reported]** · **[planned]** (see `ARCHITECTURE.md`).

## 1. Local setup (synthetic demo) [verified against README]

Requires Python 3.11+ and a local Chromium. Linux is the reference platform. On macOS, point `PAPERHOME_CHROMIUM` at a Chromium or Chrome binary, or use Playwright's bundled browser.

```sh
python3 -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
cp examples/runtime.env .env      # .env is ignored by Git
. ./.env
python tools/setup.py             # fictional household, neutral art, random admin password
python tools/sync.py              # sync (skips unconfigured integrations) + render
python -m uvicorn --app-dir app server:app --host 127.0.0.1 --port 8080 --no-access-log --no-proxy-headers
```

The admin password is in `data/private/admin-password`. Sign in as `admin` at `http://127.0.0.1:8080/`.

`requirements.txt` pins the top-level packages to the versions running in production. `docs/production-dependencies.txt` is the full frozen production set [verified 2026-12-29 against `pip freeze` on the server].

## 2. Tests

```sh
# in a fresh demo copy after tools/setup.py
PYTHONPATH=app python -m unittest discover -s tests -v
PAPERHOME_CHROMIUM=/path/to/chromium python tools/sync.py   # renders all four images
```

- **[verified 2026-12-29]** 84 tests, all passing; 1 skipped (font binaries not installed). Run in a clean export (`git ls-files -co --exclude-standard`) after `tools/setup.py`, Python 3.12, macOS. `tools/sync.py` rendered all four demo images with local Chrome.
- **Household comparison (maintainers):** copy the household config from the private workspace into a scratch copy of this tree with a copy of production data, render with `PAPERHOME_MANUAL_RENDER=1 python app/render.py`, and compare with the private code's output. On 2026-12-29 all four images were pixel-identical.
- Not covered by tests: real Tizen firmware, hardware wake and power, Google OAuth, Home Assistant, live feeds, the shopping deployment. Say so when reporting results.

## 3. Private configuration (maintainers) [planned layout, folders created 2026-12-28]

Household values never live in this repository. The private workspace sits next to it:

```text
~/Projects/PaperHomePrivate/          never published, not a Git remote
├── server/credentials/   OAuth client, HA token (currently empty: nothing moved yet)
├── server/household/     installation config, guest suite data
├── tizen/signed-packages/
├── artwork/              artwork without redistribution rights
├── backups/              verified snapshots of the original repos
└── development-notes/    checkpoints, migration plans, HANDOFF-private.md
```

The goal is for the runtime to load private values through environment variables (`PAPERHOME_*`, `SHOP_*`, `PAPERHOME_ADMIN_PASSWORD_FILE`, ...) and paths under `data/private/`, so the same code runs both the demo and the household. Until the migration is done, the household install still runs from the private 2.5.0 code.

## 4. Privacy scan before every commit

Run this from the repository root. Investigate every hit before you commit:

```sh
git diff --cached --name-only
git diff --cached | grep -nEi \
  '([0-9]{1,3}\.){3}[0-9]{1,3}|@[a-z0-9-]+\.[a-z]{2,}|token|secret|password|api[_-]?key|ssid|wifi|\.ts\.net|sensor\.|todo\.|calendar\.' \
  | grep -vE '192\.0\.2\.|198\.51\.100\.|203\.0\.113\.|127\.0\.0\.1|0\.0\.0\.0'
```

Also check that no files under `data/`, `output/`, `*.db`, `*.log`, `*.wgt` or `themes/*/artwork/` are staged. [planned] An automated privacy check script is on the migration roadmap.

## 5. Deployment (maintainers only, never without an explicit request)

**[reported]** The current production procedure:

1. Before changing anything, compare the live files with the expected hashes. Files on the live server can drift from the Mac copy. 31 differed at the 2026-12-28 checkpoint.
2. Back up the affected live files and keep a rollback snapshot.
3. Copy over only the intended files. Preserve ownership. Never overwrite live settings, caches, `data/` or `output/`.
4. Restart the affected units, then check `/health`, authenticated settings access, image delivery to an allowed display IP, and memory headroom.

Host details (SSH alias, addresses, unit paths) are private. The private repo has an `ssh.conf` template and the real `ssh.local.conf`. **[planned]** Parameterized deploy examples will be added under `deploy/`.

Display rollouts (new Tizen packages) happen through the server's package host and are covered in the PaperHome repo's `docs/DEVELOPMENT.md`. Agents must not trigger installs or wakes.

## 6. Git and GitHub

- `origin` = `https://github.com/markdinh/paperhome-server` (fetch). The push URL is set to `file:///dev/null` locally on purpose.
- Work on local branches (e.g. `migration/2.5.0`) from `origin/main`. Pushing and releases happen only when the maintainer asks.
- Public contributions to keep in mind live in the client repo: issue #1 (EM32DX compatibility) and PR #2 (start after every boot).

## 7. MCP (Model Context Protocol)

**No MCP server is required** to develop, test or deploy this project, in either Codex or Claude Code. Neither repository has a project MCP config (`.mcp.json` or `.codex/`) [verified].

| Tool | MCP status |
|---|---|
| Codex | Uses the ChatGPT app's built-in `node_repl` MCP server for shell and JS execution. It isn't project-specific and needs no setup. [verified in local Codex config, values not copied] |
| Claude Code | Uses built-in tools. Account connectors (mail, chat, drives) aren't needed and shouldn't be used for this project unless asked. |
| Design Studio MCP (optional, private experiment) | A Mac-only stdio FastMCP adapter (`mcp>=1.12,<2`, Jinja2, Pillow, Playwright, qrcode) exposes `design_catalog`, `inspect_design`, `render_sample` and `save_design_draft` for previewing editions. It lives in the private repo's `private/experiments/` and isn't part of this codebase. |

If you add an MCP server to this project, register it per user (`claude mcp add ...` or `~/.codex/config.toml`) and pass credentials through environment variables. Never commit tokens. A committed `.mcp.json` may only reference env var names.
