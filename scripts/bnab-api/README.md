# BNAB API CLI (`scripts/bnab-api`)

Local tooling for [https://bnab.top](https://bnab.top) (self-hosted Budgero):

- **Write** transactions through the official **Push API** (AES-256-GCM + bearer token).
- **Read / sort / cluster** from a local CSV export or decrypted workspace SQLite (ledger is E2E-encrypted on the server — there is no open CRUD list API).
- **Apply** reviewed category suggestions via `transactions.updateByRef` for Push-origin rows.

## Setup

```bash
cd scripts/bnab-api
python -m venv .venv
# Windows: .venv\Scripts\activate
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
# Edit .env: BNAB_USERNAME, BNAB_PASSWORD, BNAB_BUDGET_KEY
```

`BNAB_BUDGET_KEY` is the same 32-byte space key Budgero uses for encryption (Base64 or hex). Required for Push encrypt/decrypt.

Secrets, decrypted `.db` files, review JSON, and `data/` working files are gitignored.

## Commands

```bash
python cli.py auth                          # login + spaces + push status
python cli.py push-token --regenerate       # create token → saved to .env
python cli.py push-add --account-id 1 --category-id 5 \
  --date 2026-03-01 --amount -12500 --payee "Coffee"
python cli.py push-update --message-id <uuid> --category-id 12
python cli.py push-delete --message-id <uuid>
python cli.py queue                         # pending encrypted mutations
python cli.py queue --stats
python cli.py blob --space-id <id> --out data/blob.bin

# Workspace rules (download encrypted blob → mutate SQLite → upload)
python cli.py rule-ensure --memo-contains LIDL \
  --category Groceries --label Groceries --label-color "#22AA44"
# Omit --account for any-account rules (preferred for payee/memo rules).
python cli.py rule-ensure ... --dry-run          # no upload
python cli.py rule-ensure ... --no-apply-existing  # rule/label only
python cli.py rules-apply                        # re-run all continuous rules

# Recurrent ING Cont Tinel / Cont Monica replace (see bnab-ing-import skill)
python ing_reimport.py --tinel PATH_TINEL.csv --monica PATH_MONICA.csv
python ing_reimport.py --dry-run
python replace_accounts_from_csv.py --dry-run
python fix_inflow_income.py
python finish_income_rules.py

# Local analysis (CSV export from Budgero UI, or decrypted .db)
python cli.py sort -i data/export.csv --month 2026-02 --uncategorized
python cli.py export-uncategorized -i data/export.csv -o data/uncategorized.json
python cli.py cluster -i data/export.csv -o data/cluster-review.json

# Apply (dry-run by default)
python cli.py apply-clusters -r data/cluster-review.json
python cli.py apply-clusters -r data/cluster-review.json --apply
```

## Recurrent ING reimport

Full procedure: [`docs/bank-import-ing.md`](../../docs/bank-import-ing.md) · skill **`bnab-ing-import`**.

`ing_reimport.py` = convert → clear/replace Cont Tinel + Cont Monica → continuous rules → Income/credit-line fix → savings IBAN rules last. Prefer this over Enable Banking when memo detail matters.

CLI `--amount` uses **signed milliunits** (`-12500` = −12.50); the client maps that to Push `inflow` / `outflow`. Encrypted payloads use `{ "op", "args", "v": 2 }` with `message_id` on the HTTP body (see `/api/v1/push/spec`).

Every successful Push write appends to `data/message_ids.jsonl` so later `updateByRef` / clustering can address those rows.

## End-to-end: bank import → rules (preferred) or cluster

**Preferred ( Cont Tinel / Cont Monica wipe + full history):** `python ing_reimport.py …` then spot-check Incasare / savings / credit-line in the UI.

**Additive UI import + clustering:**

1. Convert ING extracts (`bankImport/` + [`docs/bank-import-ing.md`](../../docs/bank-import-ing.md)).
2. Import in the Budgero UI **or** batch with `push-add` (API-managed rows keep `message_id`s).
3. Prefer `rule-ensure` for stable memo/payee patterns.
4. Or export CSV → `cluster` → edit review → `apply-clusters --apply` for Push-origin rows.
5. Confirm Uncategorized counts; remember sidebar = all-time, register filter = date range (default 180 days).

### Clustering rule

Normalize payee/memo (uppercase, strip card/terminal noise) → group uncategorized txs → suggest the most common already-categorized category for that payee key → write review JSON before any mutation.

## Push vs blob-only rows

| Origin | How to change category |
|--------|------------------------|
| Created via Push (`message_id` in log / review) | `apply-clusters --apply` → `transactions.updateByRef` |
| Imported only into the encrypted workspace | Not addressable by Push. Use UI, **or** decrypt locally and call `@budgero/core` `recategorizeTransaction`, then let the normal client sync the blob. |

### Blob-only apply (phase 2)

Do **not** invent a second encryption scheme or patch server SQL.

1. Download blob: `python cli.py blob --space-id <id>`.
2. Decrypt with the same space key using Budgero / `@budgero/core` workspace crypto (same path the web client uses).
3. Open the SQLite workspace and call `recategorizeTransaction` (see `packages/core/docs/service-api.md`) for each blob-only id from `apply-result.json`.
4. Upload/sync through the normal app client so the encrypted blob round-trips correctly.
5. Verify at https://bnab.top — Uncategorized counts and empty/acked Push queue.

## Encryption framing

Push payloads match `/api/v1/push/spec` and `MutationEncryption`:

`Base64( SHA-256(spaceKey)[32] ‖ IV[12] ‖ ciphertext‖tag )` with AES-256-GCM.

## Safety

- Never commit `.env`, budget keys, or decrypted databases.
- `apply-clusters` is **dry-run by default**; require `--apply`.
- Prefer Push queue + app apply over rewriting server blobs blindly.
