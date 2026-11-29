---
name: bnab-ing-import
description: >-
  Convert ING Romania Home'Bank CSV exports and replace Cont Tinel / Cont Monica
  in live Budgero (bnab.top). Use when importing Tranzactii_*.csv, reimporting
  ING extracts, clearing Cont Tinel/Monica bank history, or recurrent bankImport
  refresh (not Enable Banking sync).
---

# BNAB ING import (recurrent)

Prefer this over Enable Banking when memos need full Home'Bank detail for rules.

## Source of truth

| Piece | Path |
|-------|------|
| Drop folder (gitignored extracts) | `bankImport/` |
| Converter | `bankImport/convert_ing_ro_to_budgero.py` |
| Orchestrator | `scripts/bnab-api/ing_reimport.py` |
| Replace-only | `scripts/bnab-api/replace_accounts_from_csv.py` |
| Income + credit-line | `scripts/bnab-api/fix_inflow_income.py` |
| Savings IBAN last | `scripts/bnab-api/finish_income_rules.py` |
| API secrets | `scripts/bnab-api/.env` (see `bnab-api` skill) |

Mapped Budgero CSVs land in:

- `bankImport/out/budgero_mapped_constantin_bogza.csv` → **Cont Tinel**
- `bankImport/out/budgero_mapped_monica_vlad.csv` → **Cont Monica**

Do not commit raw bank files or mapped CSVs.

## One-shot reimport (default)

1. Drop two `Tranzactii_*.csv` files in `bankImport/` (or pass paths).
2. From repo root:

```powershell
cd d:\git\bnab\scripts\bnab-api
python ing_reimport.py --tinel ..\..\bankImport\Tranzactii_TINEL.csv --monica ..\..\bankImport\Tranzactii_MONICA.csv
```

Omit `--tinel` / `--monica` to auto-pick the two newest `bankImport/Tranzactii_*.csv` (larger file → Cont Tinel).

Dry-run (convert + local blob mutate, no upload):

```powershell
python ing_reimport.py --tinel PATH --monica PATH --dry-run
```

Already converted mapped CSVs:

```powershell
python ing_reimport.py --skip-convert
```

## What the pipeline does

1. Flatten ING multi-line CSV → Budgero `Date,Payee,Amount,Memo,Category,Account` (signed Amount; full Memo).
2. Download workspace blob; **delete all transactions** on Cont Tinel + Cont Monica; import CSVs as Uncategorized.
3. Upload blob; apply all continuous memo rules.
4. Uncategorized inflows → **Income**, except `Suma transferata din linia de credit` → **Rent / Mortgage / Debt**.
5. Re-apply savings IBAN rules **last** so they win over broad `Incasare → Income`.

## Account mapping

| ING export | Budgero account |
|------------|-----------------|
| Constantin / Cont Tinel | Cont Tinel (id 1) |
| Monica Vlad / Cont Monica | Cont Monica (id 2) |

## Convert only

```powershell
cd d:\git\bnab\bankImport
python convert_ing_ro_to_budgero.py --tinel .\Tranzactii_A.csv --monica .\Tranzactii_B.csv
```

## Rules agents must not break

- Credit-line draws are **not** Income.
- After any bulk “Incasare → Income”, always run `finish_income_rules.py` (or full `ing_reimport.py`) so savings IBANs restore.
- Prefer CSV reimport over bank sync when memo detail matters for rules.
- Never print or commit `.env` secrets.

## Verify

```powershell
cd d:\git\bnab\scripts\bnab-api
python cli.py auth
```

Then spot-check Cont Tinel / Cont Monica balances and a few Incasare / savings / credit-line memos in the UI at https://bnab.top.
