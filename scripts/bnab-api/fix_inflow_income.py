"""Categorize Cont Tinel/Monica uncategorized inflows as Income (except credit-line draws)."""
from __future__ import annotations

import json
from typing import Any

from client import BnabClient
from workspace import (
    _open_db,
    _require_one,
    download_workspace,
    ensure_memo_account_rule,
    upload_workspace,
)

ACCOUNT_IDS = (1, 2)  # Cont Tinel, Cont Monica
INCOME_ID = 1
UNCATEGORIZED_ID = 2
DEBT_CATEGORY = "Rent / Mortgage / Debt"

# Memo/payee rules to keep continuous after future imports.
INCOME_RULES = [
    ("Incasare", "Incasare → Income"),
    ("Schaeffler Technologies Engineering", "Schaeffler → Income"),
    ("SCHAEFFLER MOTION TECHNOLOGIES", "Schaeffler Motion → Income"),
    ("VITESCO TECHNOLOGIES ENGINEERING", "Vitesco → Income"),
    ("LINGUISTIC GUIDE SRL", "Linguistic Guide → Income"),
    ("A.N.P.C.D.E.F.P", "ANPCDEFP → Income"),
    ("Dobanda aferenta depozitului", "Deposit interest → Income"),
    ("Lichidare depozit", "Deposit liquidation → Income"),
]

CREDIT_LINE_MEMO = "Suma transferata din linia de credit"


def main() -> int:
    client = BnabClient()
    sqlite_bytes, meta = download_workspace(client)
    con, path = _open_db(sqlite_bytes)
    try:
        income_id = int(
            _require_one(
                con,
                "SELECT ID FROM categories WHERE Name = 'Income' COLLATE NOCASE",
                (),
                "Income",
            )["ID"]
        )
        uncat_id = int(
            _require_one(
                con,
                "SELECT ID FROM categories WHERE Name = 'Uncategorized' COLLATE NOCASE",
                (),
                "Uncategorized",
            )["ID"]
        )
        placeholders = ",".join("?" * len(ACCOUNT_IDS))

        # Credit-line draws are not income — park them under debt.
        debt = con.execute(
            "SELECT ID FROM categories WHERE Name = ? COLLATE NOCASE",
            (DEBT_CATEGORY,),
        ).fetchone()
        debt_id = int(debt["ID"]) if debt else None

        credit_updated = 0
        if debt_id is not None:
            credit_updated = con.execute(
                f"""
                UPDATE transactions
                SET CategoryID = ?
                WHERE AccountID IN ({placeholders})
                  AND CategoryID = ?
                  AND InflowNative > 0
                  AND (
                    Payee LIKE ?
                    OR Memo LIKE ?
                  )
                """,
                (
                    debt_id,
                    *ACCOUNT_IDS,
                    uncat_id,
                    f"%{CREDIT_LINE_MEMO}%",
                    f"%{CREDIT_LINE_MEMO}%",
                ),
            ).rowcount

        income_updated = con.execute(
            f"""
            UPDATE transactions
            SET CategoryID = ?
            WHERE AccountID IN ({placeholders})
              AND CategoryID = ?
              AND InflowNative > 0
            """,
            (income_id, *ACCOUNT_IDS, uncat_id),
        ).rowcount

        con.commit()
        con.close()
        new_bytes = path.read_bytes()
        client.login()
        result = upload_workspace(client, new_bytes, meta, out_of_band=True)
        version = result.get("version") if isinstance(result, dict) else None
    finally:
        try:
            con.close()
        except Exception:  # noqa: BLE001
            pass
        path.unlink(missing_ok=True)

    rule_results: list[dict[str, Any]] = []
    for memo, name in INCOME_RULES:
        r = ensure_memo_account_rule(
            client,
            memo_contains=memo,
            category_name="Income",
            rule_name=name,
            apply_existing=True,
        )
        rule_results.append(
            {
                "name": name,
                "rule_id": r.rule_id,
                "created": r.rule_created,
                "matched": r.matched_transactions,
                "updated": r.updated_transactions,
                "version": r.new_database_version,
            }
        )

    # Continuous rule for credit-line draws → debt (not Income).
    debt_rule = ensure_memo_account_rule(
        client,
        memo_contains=CREDIT_LINE_MEMO,
        category_name=DEBT_CATEGORY,
        category_group="NEEDS",
        rule_name="Credit line draw → Debt",
        apply_existing=True,
    )

    print(
        json.dumps(
            {
                "blob_after_bulk": version,
                "credit_line_to_debt": credit_updated,
                "uncategorized_inflow_to_income": income_updated,
                "income_rules": rule_results,
                "credit_line_rule": {
                    "rule_id": debt_rule.rule_id,
                    "created": debt_rule.rule_created,
                    "matched": debt_rule.matched_transactions,
                    "updated": debt_rule.updated_transactions,
                    "version": debt_rule.new_database_version,
                },
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
