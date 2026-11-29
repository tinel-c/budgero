# BNAB — Agent Memory

Short topic map for agents. **Full requirements:** [REQUIREMENTS.md](REQUIREMENTS.md)  
Also mirrored in agent stores as `memory/bnab-requirements.md`.

## Identity

- **BNAB** — self-hosted YNAB-inspired envelope budgeting.
- Method: RTA → categories; Available guides spend; move money when plans change.
- Live: **https://bnab.top/** · Repo: `tinel-c/bnab` · Local: `d:\git\bnab`

## Ops (current)

| Item | Value |
|------|--------|
| VPS | `192.255.242.134` · Ubuntu 26.04 · `BogzaServer` |
| SSH | `bnab-vps` · root · key `bnab_ubuntu_install_ed25519` (key-only) |
| App | `/opt/bnab` · Docker: db/api/web/caddy |
| Auth | nginx basic · `/root/bnab-https-credentials.txt` |
| DNS | Spaceship · A `@`/`www` → VPS IP |
| CD | `.github/workflows/deploy.yml` · secrets in [CD.md](CD.md) |

## Stack

FastAPI + Postgres (milliunits) · Vite/React SPA + PWA · Caddy TLS  
Perf: lazy pages, nginx gzip/cache, API GZipMiddleware, SW network-first HTML  
Layout: sidebar ≥900px; bottom nav ≤899px; fluid clamp + content-visibility

## Skills

`bnab-ssh` · `bnab-deploy` · `bnab-git` (under `.cursor/skills/`)

## Status snapshot

**Done:** adaptive/responsive UI + PWA, Plan/Home/Accounts/Register, assign/move, Beginner template, HTTPS on bnab.top, harden SSH/UFW, speed hardening, CD workflow (enable via Actions secrets).

**Next (see REQUIREMENTS §2.2 / §8):** wire GHA secrets, app auth, credit cards, transfers, splits, reconcile, targets, reports, CSV import, deploy key, backups.

## Invariants

- Milliunits integers; RTA = cash on budget − Σ available.
- Assign spends RTA; spend hits Available + account; moves preserve RTA.

## Related

- `tinel-c/ing-csv-to-ynab-csv` — future CSV import path.
