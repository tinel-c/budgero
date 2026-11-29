---
name: bnab-api
description: >-
  Programmatic access to self-hosted Budgero at bnab.top via scripts/bnab-api
  (JWT login, Push API, queue, blob). Use when calling the Budgero API, testing
  auth, pushing transactions, managing BNAB_PUSH_TOKEN / BNAB_BUDGET_KEY, or
  debugging API connectivity to bnab.top.
---

# BNAB / Budgero API

## Source of truth

- CLI + client: `scripts/bnab-api/` (`cli.py`, `client.py`, `crypto_push.py`)
- Secrets: `scripts/bnab-api/.env` (gitignored) — copy from `.env.example`
- Live base URL: `https://bnab.top`
- UI Push settings: https://bnab.top/settings/api
- Memory: user store `memory/budgero-api.md`
- ING Cont Tinel/Monica replace: skill `bnab-ing-import` · `ing_reimport.py`
- Workspace map: `docs/WORKSPACE.md`
- Never print or commit passwords, budget keys, or push tokens

## Env vars

| Var | Purpose |
|-----|---------|
| `BNAB_BASE_URL` | Default `https://bnab.top` |
| `BNAB_USERNAME` / `BNAB_PASSWORD` | Local auth (`POST /api/v1/auth/local/login`) |
| `BNAB_BUDGET_KEY` | 32-byte space key as **Base64** (~44 chars, often ends with `=`) or 64-char hex. Same key as UI “Reveal Encryption Key”. Not the login/master password. |
| `BNAB_PUSH_TOKEN` | 64-char hex Push API token (plaintext shown only at generate time) |
| `BNAB_DEFAULT_*` | Optional defaults for `push-add` |

## Get secrets from the UI

1. Unlock the workspace in the browser (space key must be loaded).
2. Open **Settings → Push API** (`/settings/api`).
3. **Reveal Encryption Key** → copy Base64 → `BNAB_BUDGET_KEY`.
4. Generate / regenerate Push token → copy once → `BNAB_PUSH_TOKEN` (regenerate invalidates the previous token).

CLI can also regenerate and persist the push token:

```powershell
cd d:\git\bnab\scripts\bnab-api
python cli.py push-token --regenerate
```

## Auth model (do not mix)

| Endpoint | Auth |
|----------|------|
| `GET /api/v1/health` | none |
| `POST /api/v1/auth/local/login` | username + password → JWT |
| `GET /api/v1/budget-spaces` | JWT |
| `GET/POST/PUT/DELETE /api/v1/push/token` | JWT (management) |
| `GET /api/v1/push/info` | **JWT** (not the push token) |
| `GET /api/v1/push/queue` | JWT |
| `GET /api/v1/push/stats` | JWT (not `/queue/stats`) |
| `GET /api/v1/database/blob?space_id=` | JWT; send `X-Budgero-Protocol: 7` (or ≥ blob format) |
| `POST /api/v1/push` | **Push bearer token** only |
| `GET /api/v1/push/spec` | none |

Known pitfall: sending `BNAB_PUSH_TOKEN` to `/push/info` yields `401 invalid token` from JWT middleware. That does **not** mean the push token is bad. Prove push auth with `POST /api/v1/push`.

## Smoke test

```powershell
cd d:\git\bnab\scripts\bnab-api
python cli.py auth
```

Expect: health healthy, login ok, spaces listed, push token status ok, push info ok (JWT).

Prove Push token without a real mutation by posting a throwaway payload, then clear the queue (JWT):

```powershell
python -c "from client import BnabClient; c=BnabClient(); r=c.session.post(c._url('/api/v1/push'), headers={'Authorization':'Bearer '+c.push_token,'Content-Type':'application/json'}, json={'encrypted_payload':'dGVzdA==','message_id':'probe'}); print(r.status_code, r.text[:200]); c.login(); print(c.session.delete(c._url('/api/v1/push/queue'), headers=c._auth_headers()).status_code)"
```

Prefer real writes via:

```powershell
python cli.py push-add --account-id <id> --category-id <id> --date YYYY-MM-DD --amount -12500 --payee "Coffee"
```

Amounts are signed milliunits (`-12500` = −12.50). Push framing: AES-256-GCM with salt = SHA-256(spaceKey); see `crypto_push.py` and `/api/v1/push/spec`.

## Live space (bnab.top)

As of 2026-11-28:

- User: `admin` (self-host local auth)
- Primary space: **My budget** — `e543161b-df9b-45d6-83fd-735a77124e2a`
- Push token is bound to that `space_id` (`GET /api/v1/push/token` under JWT)

## Blob / E2E notes

- Server blob is Budgero envelope `BGE1` encrypted with the **Base64 space-key string** as passphrase (PBKDF2 + AES-GCM), then LZ4-compressed SQLite inside.
- `encrypted_space_key` on space list is wrapped for the user’s master password — not `BNAB_BUDGET_KEY`.
- Ledger is E2E-encrypted: no open CRUD list API. Read path = UI CSV export or decrypt blob locally. Push can address rows by `message_id` (`updateByRef` / `deleteByRef`).

## Workspace rules (programmatic)

Push API cannot create rules/labels. Use blob mutate/upload:

```powershell
cd d:\git\bnab\scripts\bnab-api
pip install -r requirements.txt
python cli.py rule-ensure --account "Cont Tinel" --memo-contains LIDL `
  --category Groceries --label Groceries --label-color "#22AA44"
```

Flow (`workspace.py` + `envelope.py`):

1. JWT download `/api/v1/database/blob?space_id=…` (`X-Budgero-Protocol`)
2. Decrypt BGE1 → LZ4 → SQLite
3. Ensure label + continuous rule (memo contains AND account is)
4. Optionally update matching transactions’ `CategoryID` / `LabelID`
5. Re-encrypt and `POST` blob with `X-Out-Of-Band: 1` + CAS `X-Database-Version`

Flags: `--dry-run` (no upload), `--no-apply-existing` (rule/label only).

## Related

- SSH / VPS: skill `bnab-ssh` · app dir `/opt/budgero`
- Deploy: skill `bnab-deploy`
- Bank CSV import: memory `budgero-ing-import.md`
- README: `scripts/bnab-api/README.md`
