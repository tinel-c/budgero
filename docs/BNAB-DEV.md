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

Prefer official image:

```powershell
pwsh scripts\bnab-deploy.ps1 -Mode Official
pwsh scripts\bnab-deploy.ps1 -Mode Official -DryRun
```

Custom (unpublished app/server changes):

```powershell
pwsh scripts\bnab-deploy.ps1 -Mode Custom
```

Health: `https://bnab.top/api/v1/health` · Compose on VPS: `/opt/budgero`.

## npm scripts

| Script | Calls |
|--------|--------|
| `pnpm run bnab:setup` | `scripts/bnab-setup-dev.ps1` |
| `pnpm run bnab:test` | `scripts/bnab-test.ps1` |
| `pnpm run bnab:build` | `scripts/bnab-build-selfhost.ps1` |
| `pnpm run bnab:sync` | `scripts/bnab-sync-upstream.ps1` |
| `pnpm run bnab:deploy` | `scripts/bnab-deploy.ps1 -Mode Official` |

## Policy

- App patches under `packages/**` → PR via `fork` to upstream; no BNAB ops commits on those branches.
- Ops-only → commit on `chore/bnab-overlay`.
- Never commit secrets (see `.cursor/rules/bnab-secrets.mdc`).
