---
name: bnab-git
description: >-
  Operate the BNAB GitHub repository (tinel-c/bnab): status, branches, commits,
  PRs, and release tags. Use when working with the BNAB git remote, opening PRs,
  checking CI, or when the user asks about the BNAB GitHub repo.
---

# BNAB Git

## Repository

- Local: `d:\git\bnab` (or workspace root)
- Remote: `https://github.com/tinel-c/bnab` (or `git@github.com:tinel-c/bnab.git`)
- Default branch: `main`

## Quick checks

```powershell
git -C d:\git\bnab status -sb
git -C d:\git\bnab remote -v
gh repo view tinel-c/bnab
gh pr list --repo tinel-c/bnab
```

## Branch & PR workflow

1. `git checkout -b feat/<short-name>` from up-to-date `main`
2. Commit only when the user asks (follow repo commit rules)
3. `git push -u origin HEAD`
4. `gh pr create` with Summary + Test plan

## What must stay out of git

- `scripts/bnab-api/.env` (and any real `BNAB_BUDGET_KEY` / push tokens)
- `deploy/bnab-vps/vps-connection.local.yml`
- Private keys under `deploy/bnab-vps/keys/` (`.pub` OK) and `~/.ssh`
- `bankImport/**/*.csv` and `bankImport/out/**` (converter `*.py` + `README.md` are tracked)
- Decrypted `*.db`, `*-review.json`, `message_ids.jsonl`
- Machine-local `.cursor/hooks.json` (absolute paths)

Before every commit: `git check-ignore -v` on `.env` and sample CSVs; `git status` must not list them.

## Release / deploy linkage

- Tag optional: `v0.x.y`
- After merge to `main`, deploy with skill **`bnab-deploy`**

## Related

- Workspace map: `docs/WORKSPACE.md`
- ING import: `docs/bank-import-ing.md` · skill `bnab-ing-import`
- Skills: `bnab-ssh`, `bnab-deploy`, `bnab-api`, `bnab-ing-import`
- Agent memory (personal store): `memory/budgero-api.md`, `memory/budgero-ing-import.md`
