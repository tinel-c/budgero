---
name: bnab-deploy
description: >-
  Deploy and update BNAB on the Ubuntu 26.04 VPS with Docker Compose, Caddy,
  and env secrets. Use when installing BNAB on the server, shipping a release,
  restarting services, checking remote health, or rolling back a deploy.
---

# BNAB Deploy

## Preconditions

1. Apply skill **`bnab-ssh`** — `ssh bnab-vps` must work.
2. `deploy/bnab-vps/vps-connection.local.yml` has real `ssh_host`, `ssh_user`, `app_dir`, `domain` (legacy BNAB VPS).
3. Server is Ubuntu 26.04 (or compatible) with sudo for the deploy user.
4. **Codebase is Budgero** after 2026-11-28 reset — do not assume the old FastAPI/Compose layout unless re-deploying that stack.

## Bootstrap (once)

From workstation repo root:

```powershell
pwsh deploy/scripts/bootstrap-vps.ps1
```

Script installs Docker (if missing), clones/pulls the GitHub repo into `app_dir` (default `/opt/bnab`), ensures `.env` exists from example, and runs `docker compose up -d --build`.

Manual outline if scripting fails:

1. `ssh bnab-vps` → install Docker Engine + Compose plugin; enable UFW 22/80/443.
2. `sudo mkdir -p /opt/bnab && sudo chown $USER:$USER /opt/bnab`
3. `git clone git@github.com:tinel-c/bnab.git /opt/bnab` (or HTTPS)
4. Copy `.env.example` → `.env`; set `DOMAIN`, `POSTGRES_PASSWORD`, `SECRET_KEY`
5. `cd /opt/bnab && docker compose up -d --build`
6. Hit `https://$DOMAIN/api/health` (or `/health` once API exists)

## Update (routine)

Preferred workstation sync (private repo, preserves live TLS/auth):

```powershell
pwsh deploy/scripts/deploy-sync.ps1
```

Continuous deploy (after Actions secrets — see `docs/CD.md`): push to `main` or run **Deploy to VPS**.

If the VPS has a working git remote + deploy key:

```powershell
pwsh deploy/scripts/deploy-update.ps1
```

```bash
ssh bnab-vps -- 'cd /opt/bnab && git pull --ff-only && docker compose up -d --build'
```

## Health check

```bash
ssh bnab-vps -- 'cd /opt/bnab && docker compose ps'
ssh bnab-vps -- 'curl -fsS http://127.0.0.1:8000/health || true'
```

## Rollback

```bash
ssh bnab-vps -- 'cd /opt/bnab && git log --oneline -5'
ssh bnab-vps -- 'cd /opt/bnab && git checkout <good-sha> && docker compose up -d --build'
```

## Rules

- Never commit `.env` or `vps-connection.local.yml`.
- Prefer `--ff-only` pulls; do not force-push deploy branches from the agent.
- Run DB migrations as part of API container entrypoint or an explicit compose run — document when added.
- Backups before risky schema changes: `docker compose exec db pg_dump ...`

## Related

- SSH: `bnab-ssh`
- API / Push: `bnab-api` · memory `budgero-api.md`
- GitHub: `bnab-git`
- Requirements: `docs/REQUIREMENTS.md`
- Runbook: `docs/DEPLOY.md`
- Plan: `docs/IMPLEMENTATION-PLAN.md`
