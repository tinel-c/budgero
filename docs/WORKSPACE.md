# BNAB workspace (Budgero self-host)

This Cursor workspace (`d:\git\bnab`) tracks **Budgero** upstream and BNAB self-host overlays for **https://bnab.top**.

Upstream app: [tombadilo-bombadilo/budgero](https://github.com/tombadilo-bombadilo/budgero) — local-first, E2E-encrypted envelope budgeting (React + Go + SQLite WASM).

**Full Windows loop:** [BNAB-DEV.md](BNAB-DEV.md)

## Quick start (Windows)

```powershell
pwsh scripts\bnab-setup-dev.ps1
pnpm run dev:selfhost
```

App: `http://localhost:5173` · API: `http://localhost:3001`

**Use production data from local UI:** `pwsh scripts\bnab-link-prod.ps1` then restart `dev:selfhost`. Login with production `admin` (VPS `/root/budgero-admin-credentials.txt`). Unlink: `pwsh scripts\bnab-unlink-prod.ps1`.

## Remotes and branches

| Remote | Repo | Role |
|--------|------|------|
| `upstream` | `tombadilo-bombadilo/budgero` | Main development (`master`) |
| `fork` | `tinel-c/budgero` | Personal fork / PR head |
| `bnab` | `tinel-c/bnab` | BNAB ops overlay mirror |

| Branch | Purpose |
|--------|---------|
| `master` | Fast-forward only to `upstream/master` |
| `chore/bnab-overlay` | Day-to-day BNAB work (rebases onto upstream) |
| `feat/*` | App PRs to upstream (no BNAB-only commits) |

`bnab/main` is the **legacy** pre-Budgero demo — not the app trunk.

Sync: `pwsh scripts\bnab-sync-upstream.ps1` · skill **`bnab-upstream-sync`**.

## Production

| Item | Value |
|------|--------|
| URL | https://bnab.top |
| Compose | `deploy/budgero/` on VPS (`/opt/budgero`) |
| Image | Prefer `budgero/budgero:latest` (`BUDGERO_IMAGE` override for custom) |
| TLS | Caddy + Let’s Encrypt (`deploy/budgero/Caddyfile`) |
| Health | https://bnab.top/api/v1/health |

```powershell
pwsh scripts\bnab-deploy.ps1 -Mode Official
```

## Agent skills

| Skill | Use when |
|-------|----------|
| `bnab-upstream-sync` | Rebase overlay onto upstream master |
| `bnab-api` | JWT / Push API / blob / `scripts/bnab-api` |
| `bnab-ing-import` | Recurrent ING CSV → Cont Tinel / Cont Monica |
| `bnab-deploy` | VPS Docker / Caddy / rollback |
| `bnab-domain` | Spaceship DNS and settings for bnab.top |
| `bnab-ssh` | SSH to the Ubuntu VPS |
| `bnab-git` | Remotes, PRs, secrets hygiene |

Always-apply rules: `.cursor/rules/bnab-*.mdc`.

## Tooling layout

| Path | Purpose |
|------|---------|
| `scripts/bnab-*.ps1` | Setup, test, build, sync, deploy |
| `scripts/bnab-api/` | API CLI, workspace rules, ING reimport |
| `bankImport/` | Drop ING CSVs (gitignored); keep `README.md` + `convert_*.py` |
| `deploy/budgero/` | Production Compose + Caddy |
| `deploy/bnab-vps/` | VPS connection file (local), Spaceship API env, **public** SSH keys |

## Secrets (never commit)

- `scripts/bnab-api/.env`
- `deploy/bnab-vps/vps-connection.local.yml`
- `deploy/bnab-vps/spaceship.env`
- Private keys under `deploy/bnab-vps/keys/`
- `bankImport/**/*.csv` and `bankImport/out/**`
- Decrypted workspace `.db` / review JSON

## Recurrent ING reimport

Skill **`bnab-ing-import`**:

```powershell
cd d:\git\bnab\scripts\bnab-api
python ing_reimport.py --tinel PATH_TINEL.csv --monica PATH_MONICA.csv
```
