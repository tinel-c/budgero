# BNAB development loop

Windows-first runbook for local Budgero + BNAB overlays targeting **https://bnab.top**.

Main development path: `upstream/master` ([tombadilo-bombadilo/budgero](https://github.com/tombadilo-bombadilo/budgero)).  
Day-to-day branch: **`chore/bnab-overlay`**.

## Remotes

| Remote | Repo | Role |
|--------|------|------|
| `upstream` | `tombadilo-bombadilo/budgero` | Main development |
| `fork` | `tinel-c/budgero` | App PRs |
| `bnab` | `tinel-c/bnab` | Ops overlay mirror |

## One-time setup

```powershell
cd d:\git\bnab
pwsh scripts\bnab-setup-dev.ps1
pnpm run dev:selfhost
```

App: http://localhost:5173 · API: http://localhost:3001

Prereqs: Node 22+, pnpm 11.1.2, Go 1.26+, `air` (installed by the setup script).  
If Go is not on PATH, the setup script also picks up `%LOCALAPPDATA%\go\bin` (user-local zip install).

## Login: local vs production

Local and production each have their **own** SQLite user DB. The first local boot creates `admin` with a one-time password printed in the Air/server console (not the same as bnab.top).

| Mode | How | Login |
|------|-----|--------|
| **Local API** (default) | `pnpm run dev:selfhost` | Local `admin` + password from first-boot console |
| **Linked to prod** | `pwsh scripts\bnab-link-prod.ps1` then restart `dev:selfhost` | **Production** `admin` (see VPS `/root/budgero-admin-credentials.txt`) |

Link mode sets `packages/app/.env.development.local` (`VITE_DEV_API_PROXY=https://bnab.top`) and adds `http://localhost:5173` to production `WEBSOCKET_ALLOWED_ORIGINS` so sync works. Unlink: `pwsh scripts\bnab-unlink-prod.ps1`.

Reset a forgotten **local** password (stop the server first):

```powershell
cd d:\git\bnab\packages\server
$env:SELF_HOSTABLE='true'
.\tmp\main.exe admin reset-password --username admin --password 'YourNewPass1'
```

## Stay in sync with upstream

```powershell
pwsh scripts\bnab-sync-upstream.ps1          # fetch + rebase overlay
pwsh scripts\bnab-sync-upstream.ps1 -Push    # also force-with-lease to fork + bnab
pwsh scripts\bnab-sync-upstream.ps1 -StatusOnly
```

Cursor skill: **`bnab-upstream-sync`**. Rules under `.cursor/rules/bnab-*.mdc`.

## Test

```powershell
pwsh scripts\bnab-test.ps1
# faster iteration:
pwsh scripts\bnab-test.ps1 -SkipAppLint
```

## Build self-host binary

```powershell
pwsh scripts\bnab-build-selfhost.ps1
packages\server\budgero.exe serve
```

## Deploy

Prefer official image (clears `BUDGERO_IMAGE` pins; keeps the Cursor gateway sidecar):

```powershell
pwsh scripts\bnab-deploy.ps1 -Mode Official
pwsh scripts\bnab-deploy.ps1 -Mode Official -DryRun
```

Custom (unpublished app/server changes):

```powershell
pwsh scripts\bnab-deploy.ps1 -Mode Custom
```

Health: `https://bnab.top/api/v1/health` · Compose on VPS: `/opt/budgero`.

### Cursor AI (OpenAI-compatible gateway)

BNAB runs a sidecar that speaks OpenAI `/v1` and calls Cursor with each user’s key:

1. Build/deploy `packages/cursor-openai-gateway` as `bnab/cursor-openai-gateway:local` (compose service `cursor-openai-gateway`; Caddy path `/cursor-openai/*`).
2. In Budgero → Settings → AI Assistant:
   - Provider: **OpenAI Compatible**
   - Endpoint URL: `https://bnab.top/cursor-openai/v1`
   - API key: your **Cursor** API key
   - Model: e.g. `composer-2.5` (use Test connection)
3. Health: `https://bnab.top/cursor-openai/health`

Domain and DNS (Spaceship): `pwsh scripts/bnab-domain.ps1 info`. Credentials in `deploy/bnab-vps/spaceship.env` (see `spaceship.env.example`).

## npm scripts

| Script | Calls |
|--------|--------|
| `pnpm run bnab:setup` | `scripts/bnab-setup-dev.ps1` |
| `pnpm run bnab:test` | `scripts/bnab-test.ps1` |
| `pnpm run bnab:build` | `scripts/bnab-build-selfhost.ps1` |
| `pnpm run bnab:sync` | `scripts/bnab-sync-upstream.ps1` |
| `pnpm run bnab:deploy` | `scripts/bnab-deploy.ps1 -Mode Official` |
| `pnpm run bnab:link-prod` | Point Vite at https://bnab.top + allow localhost WS |
| `pnpm run bnab:unlink-prod` | Point Vite back at local `:3001` |
| `pnpm run bnab:domain` | `scripts/bnab-domain.ps1` (pass args after `--`) |

## Policy

- App patches under `packages/**` → PR via `fork` to upstream; no BNAB ops commits on those branches.
- Ops-only → commit on `chore/bnab-overlay`.
- Never commit secrets (see `.cursor/rules/bnab-secrets.mdc`).
