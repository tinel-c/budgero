"""Convert ING RO Home'Bank exports and replace Cont Tinel / Cont Monica.

Pipeline:
  1. Flatten multi-line ING CSVs → Budgero CSVs (Cont Tinel / Cont Monica)
  2. Clear those accounts in the live blob and reimport
  3. Apply continuous rules
  4. Bulk-fix uncategorized inflows → Income (credit-line → Debt)
  5. Re-apply savings IBAN rules last (they must win over Incasare → Income)
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CONVERT = ROOT / "bankImport" / "convert_ing_ro_to_budgero.py"
OUT_TINEL = ROOT / "bankImport" / "out" / "budgero_mapped_constantin_bogza.csv"
OUT_MONICA = ROOT / "bankImport" / "out" / "budgero_mapped_monica_vlad.csv"


def _run_module(script: Path, argv: list[str] | None = None) -> dict | None:
    cmd = [sys.executable, str(script), *(argv or [])]
    proc = subprocess.run(
        cmd,
        cwd=str(script.parent),
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(
            f"{script.name} failed ({proc.returncode}):\n"
            f"{proc.stdout}\n{proc.stderr}"
        )
    out = (proc.stdout or "").strip()
    if not out:
        return None
    # Prefer a full JSON object (pretty-printed); else keep raw stdout.
    start = out.find("{")
    if start >= 0:
        try:
            return json.loads(out[start:])
        except json.JSONDecodeError:
            pass
    return {"raw": out}


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--tinel", type=Path, help="Raw ING CSV for Cont Tinel")
    p.add_argument("--monica", type=Path, help="Raw ING CSV for Cont Monica")
    p.add_argument(
        "--skip-convert",
        action="store_true",
        help="Use existing bankImport/out mapped CSVs",
    )
    p.add_argument(
        "--dry-run",
        action="store_true",
        help="Convert (unless skipped) + replace dry-run; no upload / income fixes",
    )
    p.add_argument(
        "--no-income-fix",
        action="store_true",
        help="Skip fix_inflow_income + finish_income_rules after replace",
    )
    args = p.parse_args()

    result: dict = {"steps": []}

    if not args.skip_convert:
        convert_argv: list[str] = []
        if args.tinel:
            convert_argv += ["--tinel", str(args.tinel)]
        if args.monica:
            convert_argv += ["--monica", str(args.monica)]
        conv = subprocess.run(
            [sys.executable, str(CONVERT), *convert_argv],
            cwd=str(CONVERT.parent),
            capture_output=True,
            text=True,
            check=False,
        )
        if conv.returncode != 0:
            print(conv.stdout, file=sys.stderr)
            print(conv.stderr, file=sys.stderr)
            return conv.returncode
        result["steps"].append({"convert": (conv.stdout or "").strip().splitlines()})

    replace_argv = [
        "--tinel-csv",
        str(OUT_TINEL),
        "--monica-csv",
        str(OUT_MONICA),
    ]
    if args.dry_run:
        replace_argv.append("--dry-run")

    replace = _run_module(Path(__file__).with_name("replace_accounts_from_csv.py"), replace_argv)
    result["steps"].append({"replace": replace})

    if args.dry_run or args.no_income_fix:
        print(json.dumps(result, indent=2))
        return 0

    income = _run_module(Path(__file__).with_name("fix_inflow_income.py"))
    result["steps"].append({"fix_inflow_income": income})

    finish = _run_module(Path(__file__).with_name("finish_income_rules.py"))
    result["steps"].append({"finish_income_rules": finish})

    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
