# Budgero on BNAB VPS

Deploys official `budgero/budgero` behind Caddy on **bnab.top**.

Cursor skill: **`bnab-deploy`** (preferred runbook). SSH: **`bnab-ssh`**.

```powershell
# From repo root (Windows)
scp -r deploy/budgero/* bnab-vps:/opt/budgero/
ssh bnab-vps -- 'cd /opt/bnab && docker compose down'
ssh bnab-vps -- 'cd /opt/budgero && cp -n .env.example .env && docker compose pull && docker compose up -d'
ssh bnab-vps -- 'docker compose -f /opt/budgero/docker-compose.yml logs budgero | head -n 80'
```

Prefer the **official image** (`budgero/budgero:latest`) for day-to-day. Custom `selfhost-from-dist.Dockerfile` builds are for shipping local frontend/Go changes; if Link / i18n breaks, roll back to the official image.

Workstation scripts (see [docs/BNAB-DEV.md](../../docs/BNAB-DEV.md)):

```powershell
pwsh scripts\bnab-deploy.ps1 -Mode Official
pwsh scripts\bnab-deploy.ps1 -Mode Custom   # sets BUDGERO_IMAGE
```

Admin credentials appear **once** in first-start logs → also saved to `/root/budgero-admin-credentials.txt` by the deploy script.

App: https://bnab.top · Admin: https://bnab.top/admin

Never commit `deploy/budgero/.env` on the VPS copy back into git; only `.env.example` is tracked.
