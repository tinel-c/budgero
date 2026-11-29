# BNAB workspace (Budgero self-host)

This Cursor workspace (`d:\git\bnab`) tracks **Budgero** upstream and BNAB self-host overlays for **https://bnab.top**.

Upstream app: [tombadilo-bombadilo/budgero](https://github.com/tombadilo-bombadilo/budgero) — local-first, E2E-encrypted envelope budgeting (React + Go + SQLite WASM).

## Quick start (local Budgero)

```bash
pnpm install
pnpm run setup:dev
pnpm run dev:selfhost
```

App: `http://localhost:5173` · API: `http://localhost:3001`

See root [README.md](../README.md) and [selfhost-cli.md](selfhost-cli.md).

## Remotes

| Remote | Repo | Role |
|--------|------|------|
| `upstream` | `tombadilo-bombadilo/budgero` | Upstream Budgero |
| `fork` | `tinel-c/budgero` | Personal fork / PR head |
| `bnab` | `tinel-c/bnab` | BNAB ops + docs (self-host tooling) |

Default upstream branch name is `master`. BNAB ops commits usually go to `bnab` on a `chore/*` branch (legacy `bnab/main` was the pre-Budgero demo app).

## Production

| Item | Value |
|------|--------|
| URL | https://bnab.top |
| Compose | `deploy/budgero/` on VPS (`/opt/budgero`) |
| Image | Prefer `budgero/budgero:latest` unless shipping a custom build |
| TLS | Caddy + Let’s Encrypt (`deploy/budgero/Caddyfile`) |

Deploy runbook: Cursor skill **`bnab-deploy`** · SSH: **`bnab-ssh`**.

## Agent skills (this repo)

| Skill | Use when |
|-------|----------|
| `bnab-api` | JWT / Push API / blob / `scripts/bnab-api` |
| `bnab-ing-import` | Recurrent ING Home’Bank CSV → Cont Tinel / Cont Monica |
| `bnab-deploy` | VPS Docker / Caddy / rollback |
| `bnab-ssh` | SSH to the Ubuntu VPS |
| `bnab-git` | GitHub remotes, PRs, what must stay out of git |

## Tooling layout

| Path | Purpose |
|------|---------|
| `scripts/bnab-api/` | API CLI, workspace rule ensure, ING reimport |
| `bankImport/` | Drop ING CSVs (gitignored); keep `README.md` + `convert_*.py` |
| `deploy/budgero/` | Production Compose + Caddy |
| `deploy/bnab-vps/` | VPS connection file (local) + **public** SSH keys |
| `docs/bank-import-ing.md` | ING → Budgero import reference |

## Secrets (never commit)

- `scripts/bnab-api/.env` — login, `BNAB_BUDGET_KEY`, push token
- `deploy/bnab-vps/vps-connection.local.yml`
- `deploy/bnab-vps/keys/*` private keys (`.pub` allowed)
- `bankImport/**/*.csv` and `bankImport/out/**`
- Decrypted workspace `.db` / review JSON under `scripts/bnab-api/`

Copy `scripts/bnab-api/.env.example` → `.env` and fill from Budgero **Settings → Push API**.

## Recurrent ING reimport

Skill **`bnab-ing-import`**. One-shot:

```powershell
cd d:\git\bnab\scripts\bnab-api
python ing_reimport.py --tinel PATH_TINEL.csv --monica PATH_MONICA.csv
```

Details: [bank-import-ing.md](bank-import-ing.md).
