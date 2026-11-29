# bankImport — ING extracts → Budgero

Drop raw ING exports here (`*.csv`, statement PDFs). Raw/out CSVs are gitignored; `README.md` and `convert_*.py` are tracked.

**Recurrent Cont Tinel / Cont Monica reimport:** Cursor skill `bnab-ing-import` → `scripts/bnab-api/ing_reimport.py`.

```powershell
cd d:\git\bnab\scripts\bnab-api
python ing_reimport.py --tinel ..\..\bankImport\Tranzactii_TINEL.csv --monica ..\..\bankImport\Tranzactii_MONICA.csv
```

Convert only: `python convert_ing_ro_to_budgero.py --tinel PATH --monica PATH`.

Background: agent memory `memory/budgero-ing-import.md`, [docs/bank-import-ing.md](../docs/bank-import-ing.md).

Official Budgero docs: https://budgero.app/docs/csv-import
