---
name: bnab-upstream-sync
description: >-
  Fetch and rebase BNAB overlay onto upstream Budgero master. Use when syncing
  with main development, rebasing chore/bnab-overlay, checking ahead/behind
  upstream, or before starting BNAB feature work.
---

# BNAB upstream sync

## Remotes

| Remote | Repo | Role |
|--------|------|------|
| `upstream` | `tombadilo-bombadilo/budgero` | Main development (`master`) |
| `fork` | `tinel-c/budgero` | App PRs |
| `bnab` | `tinel-c/bnab` | Ops overlay mirror |

Day-to-day branch: **`chore/bnab-overlay`**.

## Sync (preferred)

```powershell
cd d:\git\bnab
pwsh scripts\bnab-sync-upstream.ps1
# After clean rebase:
pwsh scripts\bnab-sync-upstream.ps1 -Push
```

## Manual equivalent

```powershell
git fetch upstream fork
git checkout master
git merge --ff-only upstream/master
git checkout chore/bnab-overlay
git rebase upstream/master
# fix conflicts if any, then:
git push fork chore/bnab-overlay --force-with-lease
git push bnab chore/bnab-overlay --force-with-lease
```

## Rules

- Rebase overlay onto `upstream/master`; do not merge upstream into overlay unless rebase is impossible.
- Keep `feat/*` upstream PR branches free of BNAB ops commits.
- Never force-push to `upstream`.
- After upstream releases on official image: `pwsh scripts\bnab-deploy.ps1 -Mode Official`.

## Related

- `docs/BNAB-DEV.md` · `docs/WORKSPACE.md`
- Skills: `bnab-git`, `bnab-deploy`
