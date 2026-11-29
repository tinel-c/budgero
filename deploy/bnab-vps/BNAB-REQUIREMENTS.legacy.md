# BNAB — Requirements (source of truth)

Last updated: 2026-11-27  
Product: **BNAB** (YNAB-inspired self-hosted envelope budgeting)  
Live: **https://bnab.top/** (also `https://www.bnab.top/`)  
Repo: `d:\git\bnab` · GitHub: `tinel-c/bnab` (private)

This document is the durable requirements map for humans and agents. Update it when scope or ops reality changes. Agent memory mirrors this file.

---

## 1. Product goals

1. Self-hosted clone of the **YNAB method**: give every dollar a job.
2. Money flows **Ready to Assign (RTA) → categories**; **Available** guides spending.
3. Usable as a **desktop web app** and an **installable mobile PWA** (adaptive layout).
4. Deployed on a personal **Ubuntu 26.04 VPS** with HTTPS.
5. Not a pixel-perfect YNAB clone; YNAB **information architecture** + BNAB branding.

### YNAB four rules (product intent)

| Rule | Requirement |
|------|-------------|
| 1 Give every dollar a job | Assign until RTA = 0 |
| 2 Embrace true expenses | Category targets (future); Non-Monthly groups now |
| 3 Roll with the punches | Move money between categories (WAM) |
| 4 Age your money | Age of Money metric (future) |

---

## 2. Functional requirements

### 2.1 Implemented (current demo / MVP shell)

| ID | Requirement | Status |
|----|-------------|--------|
| F-01 | Cash budget accounts (checking/savings) with balances | Done |
| F-02 | Category groups + categories | Done |
| F-03 | Month-scoped Assigned / Activity / Available | Done |
| F-04 | Ready to Assign = cash on budget − sum(available) | Done |
| F-05 | Assign from RTA into a category | Done |
| F-06 | Move money between categories | Done |
| F-07 | Income → RTA (inflow transaction, no category) | Done |
| F-08 | Spending against a category (reduces Available + account) | Done |
| F-09 | Account register (transaction list per account) | Done |
| F-10 | Home overview (RTA, accounts, recent activity) | Done |
| F-11 | Plan month switcher (prev/next) | Done |
| F-12 | Add category group / category | Done |
| F-13 | Beginner-style category template (7 groups, 22 cats) | Done |
| F-14 | Apply Beginner template via API | Done |
| F-15 | Adaptive UI: desktop sidebar + mobile bottom tabs | Done |
| F-16 | PWA: manifest, icons, service worker, standalone | Done |
| F-17 | Demo seed (paycheck + partial assign + sample spend) | Done |
| F-18 | Amounts as integer **milliunits** ($1 = 1000) | Done |
| F-19 | Responsive layout: fluid type/spacing, breakpoints ≤1100 / ≤899 / ≤380 | Done |
| F-19a | Speed: route lazy-load, Vite chunks, nginx gzip+cache, API GZip, SW network-first HTML | Done |
| F-19b | Continuous deploy: GitHub Actions → SSH sync → compose rebuild on `main` | Done |

### 2.2 Required for full YNAB-class product (not done)

| ID | Requirement | Priority |
|----|-------------|----------|
| F-20 | Credit accounts + auto Credit Card Payment category | High |
| F-21 | Transfers between accounts | High |
| F-22 | Split transactions | High |
| F-23 | Reconciliation (cleared vs statement) | High |
| F-24 | Targets (weekly/monthly/yearly/by-date), underfunded, snooze | High |
| F-25 | Auto-Assign (by targets / history) | Medium |
| F-26 | Scheduled / recurring transactions | Medium |
| F-27 | Overspend cover workflow UX (“Fix this”) | Medium |
| F-28 | Loan accounts + payoff helper | Medium |
| F-29 | Tracking accounts (off-budget) | Medium |
| F-30 | Spending + net worth reports | Medium |
| F-31 | Age of Money | Medium |
| F-32 | CSV import (YNAB / ING via `ing-csv-to-ynab-csv`) | Medium |
| F-33 | App-level auth (replace HTTP basic auth) | High |
| F-34 | Household sharing (≤6) | Low |
| F-35 | Bank sync / Direct Import | Low / later |
| F-36 | Payee rules / rename | Low |
| F-37 | 2FA | Low |
| F-38 | Multiple plans per user | Low |

### 2.3 Explicit non-goals

- Native App Store / Play Store apps (PWA is the mobile strategy).
- Pixel-perfect YNAB UI clone.
- Multi-tenant SaaS billing.
- Plaid/bank linking in the near term.

---

## 3. UX / layout requirements

### Desktop

- Left sidebar: brand, nav (Home / Plan / Accounts / Add), budget account list with balances.
- Plan: month switcher, RTA card, cash-on-budget, category table (Assigned / Activity / Available), inline assign, move money, add group/category.
- Register: open from account chip/list.

### Responsive breakpoints

| Width | Behavior |
|-------|----------|
| ≥900px | Sidebar shell; category table on Plan |
| 900–1100px | Narrower sidebar; hide secondary brand muted text |
| ≤899px | Single column + bottom tab bar; Plan as stacked group cards; sticky RTA |
| ≤380px | Compact tab labels; stack dense row headers |
| `prefers-reduced-motion` | Disable transitions/animations |
| `prefers-reduced-transparency` | Solid panel backgrounds |

### Mobile / PWA

- Bottom tab bar: Home, Plan, Accounts, Add.
- Plan as stacked group cards (not hover-dependent).
- Sticky RTA where useful; large tap targets (≥44px); `viewport-fit=cover` / safe-area.
- Fluid type/spacing via `clamp()`; `content-visibility` on long lists.
- Installable: `manifest.webmanifest`, icons 192/512, service worker (network-first HTML, SWR assets).
- Display mode: `standalone`.
- Fonts: preconnect + non-blocking Google Fonts stylesheet.

### Template (Beginner-inspired groups)

Monthly · Fun · Debt Paydown · Kids · Non-Monthly/Annual · Savings · Wish Farm  
(Condensed category set vs official YNAB Beginner Template; sample amounts for demo income ~$3,000.)

---

## 4. Technical requirements

| Area | Requirement |
|------|-------------|
| API | FastAPI, SQLAlchemy, PostgreSQL; GZip responses (≥500 B) |
| Web | Vite + React SPA; lazy route chunks; react vendor chunk |
| Money | Integer milliunits everywhere in API/DB |
| Edge | Caddy TLS (Let’s Encrypt) → nginx web → API |
| nginx | gzip; long-cache hashed `/assets/`; no-cache HTML; proxy `/api` |
| DB/API ports | Not published on host (compose network only) |
| Config | `.env` on server; `deploy/vps-connection.local.yml` gitignored |
| Secrets | Never commit passwords, private keys, live Caddy auth hashes |
| Private repo sync | Prefer tar/SSH sync (no bare clone without deploy key) |
| CD | GitHub Actions on `main` → SSH tar sync → compose rebuild (see [CD.md](CD.md)) |

### Key API surfaces (current)

- `GET /health`, `GET /api/health`
- `GET/POST /api/accounts`
- `GET /api/plan?month=YYYY-MM-01`
- `POST /api/plan/assign`, `POST /api/plan/move`
- `GET/POST /api/transactions`
- `GET /api/meta/categories`
- `POST /api/category-groups`, `POST /api/categories`
- `POST /api/templates/beginner` `{ "reset": false }`

### Budget math invariants

1. Income increases account balance and RTA (no category).
2. Assign moves value from RTA into category Available/Assigned.
3. Spend decreases account balance and category Available/Activity.
4. Move between categories does not change RTA.
5. Available carries forward across months (via month row creation).

---

## 5. Operations / infrastructure requirements

| Item | Value |
|------|--------|
| VPS | Ubuntu 26.04 · `BogzaServer` · `192.255.242.134` |
| SSH | Host alias `bnab-vps`, user `root`, key-only |
| Install key | `~/.ssh/bnab_ubuntu_install_ed25519` |
| App dir | `/opt/bnab` |
| Domain | `bnab.top` + `www.bnab.top` (Spaceship DNS A → VPS IP) |
| TLS email | `admin@bnab.top` |
| Site auth | nginx HTTP basic auth; creds in `/root/bnab-https-credentials.txt` |
| Firewall | UFW: 22, 80, 443 only |
| Compose services | `db`, `api`, `web`, `caddy` |

### Deploy requirements

1. Sync code excluding `.git`, `node_modules`, `.env`, `vps-connection.local.yml`, live `deploy/Caddyfile`, `deploy/secrets/`, `apps/web/dist`.
2. `docker compose up -d --build`.
3. Do not overwrite live Caddyfile/htpasswd on routine deploys.
4. Smoke: `/health`, authenticated `/`, `/api/plan`, `/manifest.webmanifest`, `/sw.js`.
5. Preferred path after secrets are set: Actions workflow **Deploy to VPS** on every `main` push (manual `workflow_dispatch` allowed).

### Security requirements

1. SSH `PasswordAuthentication no`, `PermitRootLogin prohibit-password`.
2. HTTPS with HSTS and baseline security headers (Caddy).
3. Basic auth until F-33 app auth ships.
4. No DB/API on public host ports.
5. CD uses a private key stored only in GitHub Actions secrets (prefer dedicated deploy key).

---

## 6. Documentation map

| Doc | Purpose |
|-----|---------|
| [REQUIREMENTS.md](REQUIREMENTS.md) | **This file** — all requirements |
| [MEMORY.md](MEMORY.md) | Short agent topic map (points here) |
| [IMPLEMENTATION-PLAN.md](IMPLEMENTATION-PLAN.md) | Phased delivery + acceptance tests |
| [DEPLOY.md](DEPLOY.md) | Deploy / HTTPS / harden runbook |
| [CD.md](CD.md) | Continuous deployment (Actions → VPS) |
| [DNS-bnab.top.md](DNS-bnab.top.md) | Spaceship DNS for bnab.top |
| [../README.md](../README.md) | Project entrypoint |

Agent stores must keep a copy of this requirements document under `memory/bnab-requirements.md`.

---

## 7. Acceptance criteria (current release)

- [x] HTTPS works on `bnab.top` and `www.bnab.top` with valid Let’s Encrypt cert.
- [x] Unauthenticated site access returns 401; authenticated access loads SPA.
- [x] Plan shows Beginner groups; assign / move / add txn work.
- [x] Mobile viewport shows bottom nav; desktop shows sidebar.
- [x] Responsive breakpoints + fluid layout (F-19).
- [x] Perf: lazy routes, gzip/cache headers, API GZip (F-19a).
- [x] PWA manifest + SW reachable.
- [x] CD workflow present; enable via Actions secrets (F-19b).
- [x] SSH key-only; UFW limited ports.

---

## 8. Open follow-ups

- [ ] Configure GitHub Actions secrets (`BNAB_VPS_*`, optional `BNAB_BASIC_AUTH`) to turn on CD.
- [ ] Replace HTTP basic auth with app login (F-33).
- [ ] GitHub deploy key on VPS (stop tar-only sync / dedicated GHA key).
- [ ] Credit cards, transfers, splits, reconcile (F-20–F-23).
- [ ] Targets + Auto-Assign (F-24–F-25).
- [ ] Reports + CSV import (F-30, F-32).
- [ ] Nightly Postgres backups.
