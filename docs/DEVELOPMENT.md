# Development — PaperHome Server

Status legend: **[verified]** · **[reported]** · **[planned]** (see `ARCHITECTURE.md`).

## 1. Local setup (synthetic demo) [verified against README]

Requires Python 3.11+ and a local Chromium. Linux is the reference platform. On macOS, point `PAPERHOME_CHROMIUM` at a Chromium or Chrome binary, or use Playwright's bundled browser.

```sh
python3 -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
test -f .env || cp examples/runtime.env .env
. ./.env
# On macOS override PAPERHOME_CHROMIUM with the local Chrome executable here.
python tools/setup.py             # fictional household, neutral art, random admin password
python tools/sync.py              # sync (skips unconfigured integrations) + render
python -m uvicorn --app-dir app server:app --host 127.0.0.1 --port 8080 --no-access-log --no-proxy-headers
```

The admin password is in `data/private/admin-password`. Sign in as `admin` at `http://127.0.0.1:8080/`.

`requirements.txt` pins the top-level packages. `docs/production-dependencies.txt` records the dependency snapshot. Verify it against the target environment before deploying.

## 2. Tests

```sh
# in a fresh demo copy after tools/setup.py
PYTHONPATH=app python -m unittest discover -s tests -v
PAPERHOME_CHROMIUM=/path/to/chromium python tools/sync.py   # renders all four images
```

- **Verified on the 2.7.0 source export** with Python 3.12 and local Chrome. All 122 tests passed and a fresh demo produced four correctly sized PNGs. A subsequent idle render can skip existing guest images. In a disposable demo, set `PAPERHOME_MAIN_ONLY=0` to include guests and `PAPERHOME_MANUAL_RENDER=1` to bypass cooldown.
- For a household comparison, use an authorized isolated copy and the same data, time, artwork and fonts on each side. Never store actual screenshots or configuration in Git. The earlier 2.5.0 pixel comparison does not establish current equivalence.
- Not covered by tests: real Tizen firmware, hardware wake and power, Google OAuth, Home Assistant, live feeds, the shopping deployment. Say so when reporting results.

## 3. Private configuration

Use a fresh export for the demo and keep credentials out of the test environment. Review `examples/runtime.env` before sourcing it. Use the same environment for the dashboard, jobs and workers. An empty display allowlist denies device access.

`app/runtime.py` loads the installation override or example, then selected shared shopping fields, then supported environment overrides. See the README for field names. Keep real configuration in protected external storage and provision runtime copies only at ignored paths. Treat the settings database, logs, outputs, backups and guest access files as private. Keep the shopping account separate.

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

For a separately approved Linux deployment, review the examples under `deploy/` against the target account, paths and service manager.

1. Record the release, live file hashes and service state. Verify a rollback snapshot of code, service definitions and affected settings. Preserve permissions and runtime data.
2. Test a staged copy before switching. Coordinate with the render lock and avoid scheduled wakes. Review `deploy/hardening.conf` against actual writable paths and Chromium requirements.
3. Switch only approved artifacts and restart only affected units. Check `/health`, Settings authentication, display access, expected PNG dimensions, diagnostics and memory. An idle guest layout can retain its previous file.
4. On failure restore prior artifacts and unit definitions from the verified snapshot, restart affected units and repeat checks. Preserve newer household data. Roll back the client separately if needed.

See the client development guide for signed packages and staged panel tests. Do not trigger a wake for a dashboard check.

## 6. Git and releases

Check `git status -sb`, `git log -5 --oneline` and `git branch -vv`. Remote-tracking refs can lag behind releases. If network access is appropriate, `git ls-remote origin refs/heads/main` checks the published tip without updating the checkout. Some maintainer clones intentionally disable pushes. Leave that protection in place. Deployment, publishing commits and creating a release each require authorization.

## 7. MCP (Model Context Protocol)

**No MCP server is required.** Codex and Claude Code can use the same local files, shell commands and tests. Neither build reads an MCP configuration. No API key, cloud account or production access is needed for the synthetic tests.

The private Design Studio experiment is parked and absent from this repository. Only when separately requested, register a local stdio entry named `paperhome_studio` in the agent's user configuration. Set the command to the isolated Python interpreter, the argument to the absolute path of the private `tools/studio_mcp.py`, and the working directory to that experiment. Its dependency file specifies `mcp>=1.12,<2`, Jinja2, Pillow, Playwright and qrcode. Use synthetic data only. Check `design_catalog` first. Inspection and sample rendering are separate from `save_design_draft`, which writes private draft state. Do not enable production access, auto-approval or network exposure.
