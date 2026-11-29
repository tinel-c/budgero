"""Clear Cont Tinel / Cont Monica and reimport from Budgero-mapped bank CSVs."""
from __future__ import annotations

import argparse
import csv
import json
import sqlite3
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
from typing import Any, Optional

from client import BnabClient
from workspace import (
    _open_db,
    _require_one,
    apply_all_continuous_rules,
    download_workspace,
    upload_workspace,
)

UNCATEGORIZED_NAME = "Uncategorized"
DEFAULT_IMPORTS = {
    "Cont Tinel": Path(__file__).resolve().parents[2]
    / "bankImport"
    / "out"
    / "budgero_mapped_constantin_bogza.csv",
    "Cont Monica": Path(__file__).resolve().parents[2]
    / "bankImport"
    / "out"
    / "budgero_mapped_monica_vlad.csv",
}


def to_milliunits(amount: str) -> int:
    value = Decimal(amount.strip().replace(",", ""))
    return int((value * Decimal(1000)).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def recalculate_account(con: sqlite3.Connection, account_id: int) -> None:
    con.execute(
        """
        WITH balances AS (
          SELECT
            ID,
            SUM(COALESCE(InflowConverted, 0) - COALESCE(OutflowConverted, 0)) OVER (
              PARTITION BY AccountID
              ORDER BY Date ASC, ID ASC
              ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
            ) AS RunningConverted,
            SUM(COALESCE(InflowNative, 0) - COALESCE(OutflowNative, 0)) OVER (
              PARTITION BY AccountID
              ORDER BY Date ASC, ID ASC
              ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
            ) AS RunningNative
          FROM transactions
          WHERE AccountID = ?
        )
        UPDATE transactions
        SET RunningBalanceConverted = balances.RunningConverted,
            RunningBalanceNative = balances.RunningNative
        FROM balances
        WHERE transactions.ID = balances.ID
        """,
        (account_id,),
    )
    row = con.execute(
        """
        SELECT RunningBalanceNative, RunningBalanceConverted
        FROM transactions
        WHERE AccountID = ?
        ORDER BY Date DESC, ID DESC
        LIMIT 1
        """,
        (account_id,),
    ).fetchone()
    native = int(row["RunningBalanceNative"]) if row else 0
    converted = int(row["RunningBalanceConverted"]) if row else 0
    con.execute(
        """
        UPDATE accounts
        SET BalanceNative = ?, BalanceConverted = ?
        WHERE ID = ?
        """,
        (native, converted, account_id),
    )


def clear_account(con: sqlite3.Connection, account_id: int) -> dict[str, int]:
    splits = con.execute(
        """
        DELETE FROM transaction_splits
        WHERE TransactionID IN (SELECT ID FROM transactions WHERE AccountID = ?)
        """,
        (account_id,),
    ).rowcount
    reviews = 0
    links = 0
    try:
        reviews = con.execute(
            "DELETE FROM bank_reviews WHERE AccountID = ?", (account_id,)
        ).rowcount
    except sqlite3.Error:
        pass
    try:
        links = con.execute(
            "DELETE FROM bank_links WHERE AccountID = ?", (account_id,)
        ).rowcount
    except sqlite3.Error:
        pass
    deleted = con.execute(
        "DELETE FROM transactions WHERE AccountID = ?", (account_id,)
    ).rowcount
    return {
        "deleted_transactions": int(deleted),
        "deleted_splits": int(splits),
        "deleted_bank_reviews": int(reviews),
        "deleted_bank_links": int(links),
    }


def import_csv(
    con: sqlite3.Connection,
    *,
    budget_id: int,
    account_id: int,
    account_name: str,
    csv_path: Path,
    uncategorized_id: int,
) -> int:
    with csv_path.open(encoding="utf-8-sig", newline="") as fh:
        rows = list(csv.DictReader(fh))
    batch: list[tuple[Any, ...]] = []
    for row in rows:
        account = (row.get("Account") or "").strip()
        if account and account.casefold() != account_name.casefold():
            raise ValueError(
                f"{csv_path.name}: row account {account!r} does not match {account_name!r}"
            )
        date = (row.get("Date") or "").strip()
        if not date:
            raise ValueError(f"{csv_path.name}: missing Date")
        amount = to_milliunits(row.get("Amount") or "0")
        inflow = amount if amount > 0 else 0
        outflow = -amount if amount < 0 else 0
        batch.append(
            (
                uncategorized_id,
                account_id,
                date,
                row.get("Memo") or "",
                0,  # Reconciled
                inflow,
                outflow,
                inflow,
                outflow,
                0,  # RunningBalanceConverted placeholder
                0,  # RunningBalanceNative placeholder
                budget_id,
                row.get("Payee") or "",
                1,  # Cleared
            )
        )
    con.executemany(
        """
        INSERT INTO transactions (
          CategoryID, AccountID, Date, Memo, Reconciled,
          InflowConverted, OutflowConverted, InflowNative, OutflowNative,
          RunningBalanceConverted, RunningBalanceNative, BudgetID, Payee, Cleared
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        batch,
    )
    return len(batch)


def replace_accounts(
    client: BnabClient,
    imports: dict[str, Path],
    *,
    dry_run: bool = False,
    apply_rules: bool = True,
) -> dict[str, Any]:
    sqlite_bytes, meta = download_workspace(client)
    con, path = _open_db(sqlite_bytes)
    notes: list[str] = []
    per_account: list[dict[str, Any]] = []
    try:
        budget_id = int(
            _require_one(con, "SELECT ID FROM budgets ORDER BY ID LIMIT 1", (), "budget")[
                "ID"
            ]
        )
        uncategorized_id = int(
            _require_one(
                con,
                "SELECT ID FROM categories WHERE Name = ? COLLATE NOCASE",
                (UNCATEGORIZED_NAME,),
                "Uncategorized category",
            )["ID"]
        )
        account_ids: list[int] = []
        for account_name, csv_path in imports.items():
            if not csv_path.is_file():
                raise FileNotFoundError(csv_path)
            account = _require_one(
                con,
                "SELECT ID, Name FROM accounts WHERE Name = ? COLLATE NOCASE",
                (account_name,),
                f"account {account_name!r}",
            )
            account_id = int(account["ID"])
            account_ids.append(account_id)
            cleared = clear_account(con, account_id)
            imported = import_csv(
                con,
                budget_id=budget_id,
                account_id=account_id,
                account_name=account_name,
                csv_path=csv_path,
                uncategorized_id=uncategorized_id,
            )
            recalculate_account(con, account_id)
            bal = con.execute(
                "SELECT BalanceNative FROM accounts WHERE ID = ?", (account_id,)
            ).fetchone()["BalanceNative"]
            per_account.append(
                {
                    "account": account_name,
                    "account_id": account_id,
                    "csv": str(csv_path),
                    **cleared,
                    "imported": imported,
                    "balance_native": int(bal),
                }
            )

        con.commit()
        con.close()
        new_bytes = path.read_bytes()

        uploaded = False
        new_version: Optional[int] = None
        if dry_run:
            notes.append("dry-run: blob not uploaded")
        else:
            client.login()
            result = upload_workspace(client, new_bytes, meta, out_of_band=True)
            uploaded = True
            if isinstance(result, dict) and result.get("version") is not None:
                new_version = int(result["version"])
            notes.append("upload ok")

        rules_result = None
        if apply_rules and not dry_run:
            rules_result = apply_all_continuous_rules(client).__dict__
            notes.append("rules re-applied")

        return {
            "space_id": meta.space_id,
            "budget_id": budget_id,
            "uploaded": uploaded,
            "new_database_version": new_version,
            "accounts": per_account,
            "rules": {
                "rules_applied": rules_result.get("rules_applied") if rules_result else None,
                "updated_transactions": rules_result.get("updated_transactions")
                if rules_result
                else None,
                "new_database_version": rules_result.get("new_database_version")
                if rules_result
                else None,
            }
            if rules_result
            else None,
            "notes": notes,
        }
    finally:
        try:
            con.close()
        except Exception:  # noqa: BLE001
            pass
        path.unlink(missing_ok=True)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--no-rules", action="store_true")
    parser.add_argument(
        "--tinel-csv",
        type=Path,
        default=DEFAULT_IMPORTS["Cont Tinel"],
    )
    parser.add_argument(
        "--monica-csv",
        type=Path,
        default=DEFAULT_IMPORTS["Cont Monica"],
    )
    args = parser.parse_args()
    result = replace_accounts(
        BnabClient(),
        {
            "Cont Tinel": args.tinel_csv,
            "Cont Monica": args.monica_csv,
        },
        dry_run=args.dry_run,
        apply_rules=not args.no_rules,
    )
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
