---
name: bnab-git
description: >-
  Operate BNAB/Budgero git remotes (upstream, fork, bnab): status, branches,
  commits, PRs. Use when working with remotes, opening PRs to Budgero, or
  pushing BNAB overlay commits.
---

# BNAB Git

## Remotes

| Remote | Repo | Role |
|--------|------|------|
| `upstream` | `tombadilo-bombadilo/budgero` | Main development (`master`) |
| `fork` | `tinel-c/budgero` | Personal fork / app PR head |
| `bnab` | `tinel-c/bnab` | Ops overlay mirror (`chore/bnab-overlay`) |

Local: `d:\git\bnab`. Day-to-day: **`chore/bnab-overlay`**.

`bnab/main` is the **legacy** pre-Budgero demo — do not treat it as the app trunk.

## Quick checks

```powershell
git -C d:\git\bnab status -sb
git -C d:\git\bnab remote -v
git -C d:\git\bnab fetch upstream fork
git -C d:\git\bnab rev-list --left-right --count chore/bnab-overlay...upstream/master
```

## Workflows

**App patch → upstream**

1. Sync overlay / update `master` from `upstream/master`
2. `git checkout -b feat/<name>` from that tip (no BNAB-only commits)
3. Push `fork` and open PR against `tombadilo-bombadilo/budgero`

**Ops-only**

1. On `chore/bnab-overlay`
2. Commit when asked; push `fork` + `bnab` (`--force-with-lease` after rebase)

Sync: skill **`bnab-upstream-sync`** · `pwsh scripts/bnab-sync-upstream.ps1`

## What must stay out of git

- `scripts/bnab-api/.env`, budget keys, push tokens
- `deploy/bnab-vps/vps-connection.local.yml`, private keys
- Bank CSVs under `bankImport/` (converter `*.py` + README tracked)
- Decrypted `*.db`, review JSON, `message_ids.jsonl`
- `.cursor/hooks.json`

## Related

- `docs/WORKSPACE.md` · `docs/BNAB-DEV.md`
- Skills: `bnab-upstream-sync`, `bnab-deploy`, `bnab-api`, `bnab-ing-import`
