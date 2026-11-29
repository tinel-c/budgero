# ING extracts → Budgero (bnab.top)

Official Budgero reference: [CSV Import & Export](https://budgero.app/docs/csv-import)

Local drop folder: `bankImport/` (raw CSVs and `out/` are gitignored; `README.md` + converter scripts are tracked).

**Cursor skill:** `bnab-ing-import` — use for every Cont Tinel / Cont Monica refresh.

Prefer Home’Bank CSV over Enable Banking when memo text must drive continuous rules.

## Recurrent Cont Tinel / Cont Monica replace

Clears **all** transactions on Cont Tinel and Cont Monica, reimports from converted CSVs, applies continuous rules, fixes Income / credit-line, then re-applies savings IBAN rules last.

```powershell
cd d:\git\bnab\scripts\bnab-api
python ing_reimport.py --tinel ..\..\bankImport\Tranzactii_TINEL.csv --monica ..\..\bankImport\Tranzactii_MONICA.csv
```

| Flag | Meaning |
|------|---------|
| (omit paths) | Auto-pick two newest `bankImport/Tranzactii_*.csv` (larger → Cont Tinel) |
| `--skip-convert` | Use existing `bankImport/out/budgero_mapped_*.csv` |
| `--dry-run` | Convert + local blob mutate; no upload / income fixes |
| `--no-income-fix` | Skip Income / credit-line / savings finish steps |

Pipeline scripts:

1. `bankImport/convert_ing_ro_to_budgero.py` — flatten RO multi-line CSV → Budgero CSV  
2. `scripts/bnab-api/replace_accounts_from_csv.py` — clear + import accounts  
3. continuous rules (`cli.py rules-apply` / replace `--` with rules)  
4. `fix_inflow_income.py` — uncategorized inflows → Income; credit-line → Debt  
5. `finish_income_rules.py` — ensure Income rules; **savings IBANs last**

Mapped outputs:

- `bankImport/out/budgero_mapped_constantin_bogza.csv` → **Cont Tinel**
- `bankImport/out/budgero_mapped_monica_vlad.csv` → **Cont Monica**

### Convert only

```powershell
cd d:\git\bnab\bankImport
python convert_ing_ro_to_budgero.py --tinel .\Tranzactii_A.csv --monica .\Tranzactii_B.csv
```

### Rules agents must not break

- Credit-line memos (`Suma transferata din linia de credit`) are **not** Income.
- After broad `Incasare → Income`, always finish with savings IBAN re-apply (`finish_income_rules.py` or full `ing_reimport.py`).
- Never commit bank CSVs, `.env`, or decrypted databases.

## Target format (Budgero template)

```text
Date,Payee,Amount,Memo,Category,Account
```

- **Negative Amount** = outflow; positive = inflow.
- Prefer `YYYY-MM-DD` and `.` decimals after conversion.
- Keep **full Memo** (rules match IBANs / Incasare / terminals in the memo).

Templates: [CSV](https://my.budgero.app/templates/budgero-import-template.csv) · [XLSX](https://my.budgero.app/templates/budgero-import-template.xlsx)

## ING Romania (Home’Bank) — raw shape

Multi-line “Excel CSV”: date row + continuation detail rows (`Data` / details / Debit / Credit).

| Raw | Budgero |
|-----|---------|
| Date row | `Date` → `YYYY-MM-DD` |
| Detail lines | `Payee` (merchant/terminal) + `Memo` (joined details) |
| Debit | negative `Amount` |
| Credit | positive `Amount` |

Related (YNAB-oriented): [tinel-c/ing-csv-to-ynab-csv](https://github.com/tinel-c/ing-csv-to-ynab-csv).

## ING Netherlands (Mijn ING)

Semicolon CSV: `Af` → negative Amount; `Bij` → positive; `Datum` `YYYYMMDD` → `YYYY-MM-DD`.

## UI-only import (no account wipe)

1. Convert → `bankImport/out/…`
2. Import in https://bnab.top (or map clean raw CSV in UI).
3. Resolve duplicates; categorize; reconcile.

## After import: clustering (optional)

Ledger is E2E-encrypted. Local clustering: [`scripts/bnab-api/README.md`](../scripts/bnab-api/README.md) (`cluster` / `apply-clusters`). Continuous memo rules via `cli.py rule-ensure` are preferred for stable payees.

## Uncategorized counts in the UI

- Sidebar badge next to an account = **all-time** uncategorized on that account.
- Register “Uncategorized (N)” = same category rule inside the **register date range** (default last **180 days**).

Widen the date range to see older uncategorized rows.
