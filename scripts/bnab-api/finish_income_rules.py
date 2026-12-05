"""Finish Income rules in one blob mutate, then re-apply savings IBAN rules last."""
from __future__ import annotations

import json
import time

from client import BnabClient
from workspace import (
    _open_db,
    apply_rule_to_matching,
    download_workspace,
    ensure_rule,
    ensure_category,
    ensure_label,
    upload_workspace,
    _require_one,
)

INCOME_RULES = [
    ("Incasare", "Incasare → Income", None),
    ("Schaeffler Technologies Engineering", "Schaeffler → Income", None),
    ("SCHAEFFLER MOTION TECHNOLOGIES", "Schaeffler Motion → Income", None),
    ("VITESCO TECHNOLOGIES ENGINEERING", "Vitesco → Income", None),
    ("LINGUISTIC GUIDE SRL", "Linguistic Guide → Income", None),
    ("A.N.P.C.D.E.F.P", "ANPCDEFP → Income", None),
    ("Dobanda aferenta depozitului", "Deposit interest → Income", None),
    ("Lichidare depozit", "Deposit liquidation → Income", None),
    ("Suma transferata din linia de credit", "Credit line draw → Debt", "Rent / Mortgage / Debt"),
]

# Re-assert savings routing after the broad Incasare rule (existing categories/labels).
SAVINGS_APPLIES = [
    ("In contul:RO22INGB0000999913277972", "Economii Cristina", "Cristina"),
    ("In contul:RO74INGB0000999904056119", "Economii Stefan", "Stefan"),
    ("In contul:RO18INGB0000999904165476", "Saving Goals", "Econimies"),
    ("In contul:RO84INGB0000999903883376", "Transfer Monica", "Savings"),
    ("RO97INGB0000999903905258", "Savings accounts", "Savings"),
    ("To account, RO11INGB0000999915462513", "Savings accounts", "transfer"),
]


def main() -> int:
    client = BnabClient()
    for attempt in range(6):
        try:
            client.login()
            break
        except RuntimeError as exc:
            if "429" not in str(exc) or attempt == 5:
                raise
            time.sleep(15 * (attempt + 1))

    sqlite_bytes, meta = download_workspace(client)
    con, path = _open_db(sqlite_bytes)
    notes = []
    try:
        budget_id = int(
            _require_one(con, "SELECT ID FROM budgets ORDER BY ID LIMIT 1", (), "budget")[
                "ID"
            ]
        )
        income_id, _ = ensure_category(con, budget_id, "Income", group_name="INCOME")
        debt_id, _ = ensure_category(
            con, budget_id, "Rent / Mortgage / Debt", group_name="NEEDS"
        )

        created = updated = applied_m = applied_u = 0
        for memo, name, category_name in INCOME_RULES:
            category_id = debt_id if category_name else income_id
            if category_name and category_name != "Rent / Mortgage / Debt":
                category_id, _ = ensure_category(
                    con, budget_id, category_name, group_name="WANTS"
                )
            rid, was_created, was_updated = ensure_rule(
                con,
                budget_id=budget_id,
                name=name,
                description=f"Memo contains {memo}",
                account_id=None,
                memo_contains=memo,
                category_id=category_id,
                label_id=None,
            )
            created += int(was_created)
            updated += int(was_updated)
            m, u = apply_rule_to_matching(
                con,
                budget_id=budget_id,
                account_id=None,
                memo_contains=memo,
                category_id=category_id,
                label_id=None,
            )
            applied_m += m
            applied_u += u

        savings_u = 0
        for memo, category_name, label_name in SAVINGS_APPLIES:
            category_id = int(
                _require_one(
                    con,
                    "SELECT ID FROM categories WHERE Name = ? COLLATE NOCASE",
                    (category_name,),
                    category_name,
                )["ID"]
            )
            label_id = int(
                _require_one(
                    con,
                    "SELECT ID FROM labels WHERE Name = ? COLLATE NOCASE",
                    (label_name,),
                    label_name,
                )["ID"]
            )
            _m, u = apply_rule_to_matching(
                con,
                budget_id=budget_id,
                account_id=None,
                memo_contains=memo,
                category_id=category_id,
                label_id=label_id,
            )
            savings_u += u

        con.commit()
        con.close()
        client.login()
        result = upload_workspace(client, path.read_bytes(), meta, out_of_band=True)
        notes.append("upload ok")
        print(
            json.dumps(
                {
                    "income_rules_created": created,
                    "income_rules_updated": updated,
                    "income_matched": applied_m,
                    "income_updated": applied_u,
                    "savings_restored_updates": savings_u,
                    "new_database_version": result.get("version")
                    if isinstance(result, dict)
                    else None,
                    "notes": notes,
                },
                indent=2,
            )
        )
    finally:
        try:
            con.close()
        except Exception:  # noqa: BLE001
            pass
        path.unlink(missing_ok=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
