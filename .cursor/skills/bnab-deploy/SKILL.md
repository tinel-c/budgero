---
name: bnab-deploy
description: >-
  Deploy and update Budgero on the BNAB VPS (bnab.top) with Docker Compose and
  Caddy. Use when installing, updating, restarting, checking health, or rolling
  back production at /opt/budgero.
---

# BNAB Deploy (Budgero)

## Preconditions

1. Skill **`bnab-ssh`** — `ssh bnab-vps` works.
2. `deploy/bnab-vps/vps-connection.local.yml` is filled (gitignored).
3. Production Compose lives in **`/opt/budgero`** (not legacy `/opt/bnab`).

## Routine update (official image)

```powershell
cd d:\git\bnab
pwsh scripts\bnab-deploy.ps1 -Mode Official
```

Equivalent manual:

```powershell
scp -r deploy/budgero/* bnab-vps:/opt/budgero/
ssh bnab-vps -- 'cd /opt/budgero && cp -n .env.example .env && docker compose pull && docker compose up -d'
```

Prefer **`budgero/budgero:latest`**. Do not rebuild custom images for routine upgrades.

## Custom image (unpublished app/server changes)

```powershell
pwsh scripts\bnab-build-selfhost.ps1
pwsh scripts\bnab-deploy.ps1 -Mode Custom
```

Uses `deploy/budgero/selfhost-from-dist.Dockerfile` when Docker is available; roll back to official image if Link/i18n breaks.

## Health

```powershell
curl.exe -fsS https://bnab.top/api/v1/health
ssh bnab-vps -- 'cd /opt/budgero && docker compose ps'
```

## Rollback

```bash
ssh bnab-vps -- 'cd /opt/budgero && docker compose pull budgero && docker compose up -d'
# or pin image tag in docker-compose.yml then up -d
```

## Rules

- Never commit `.env` or `vps-connection.local.yml`.
- No Postgres/`pg_dump` assumptions — Budgero uses SQLite volume `budgero_data`.
- Health path is `/api/v1/health`, not `:8000/health`.

## Related

- SSH: `bnab-ssh` · sync: `bnab-upstream-sync` · docs: `docs/BNAB-DEV.md`
