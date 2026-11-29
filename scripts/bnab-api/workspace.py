"""Decrypt / mutate / re-upload Budgero workspace blobs (rules, labels)."""
from __future__ import annotations

import json
import os
import sqlite3
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional

from client import BnabClient
from envelope import decrypt_workspace_blob, encrypt_workspace_blob

# Match packages/runtime sync-format.ts (snapshot format 2). Protocol may be
# higher on newer servers; 7 is accepted by the live gate for format-2 blobs.
SNAPSHOT_DATA_FORMAT_VERSION = 2
SYNC_PROTOCOL_VERSION = 7


@dataclass
class BlobMeta:
    space_id: str
    database_version: int
    mutation_version: int
    key_version: int
    data_format_version: int
    content_hash: str


@dataclass
class RuleEnsureResult:
    space_id: str
    budget_id: int
    account_id: Optional[int]
    category_id: Optional[int]
    category_created: bool
    label_id: Optional[int]
    label_created: bool
    rule_id: int
    rule_created: bool
    rule_updated: bool
    matched_transactions: int
    updated_transactions: int
    uploaded: bool
    new_database_version: Optional[int] = None
    notes: list[str] = field(default_factory=list)


@dataclass
class RulesApplyAllResult:
    space_id: str
    budget_id: int
    rules_total: int
    rules_applied: int
    rules_skipped: int
    matched_transactions: int
    updated_transactions: int
    uploaded: bool
    new_database_version: Optional[int] = None
    notes: list[str] = field(default_factory=list)
    per_rule: list[dict[str, Any]] = field(default_factory=list)


def _parse_int_header(headers: Any, name: str, default: int = 0) -> int:
    raw = headers.get(name)
    if raw is None or str(raw).strip() == "":
        return default
    return int(str(raw).strip())


def download_workspace(
    client: BnabClient, space_id: Optional[str] = None
) -> tuple[bytes, BlobMeta]:
    client.login()
    if not space_id:
        spaces = client.list_budget_spaces()
        if not spaces:
            raise RuntimeError("no budget spaces")
        space_id = str(spaces[0]["space_id"])
    assert space_id
    resp = client.session.get(
        client._url("/api/v1/database/blob"),
        headers={
            **client._auth_headers(),
            "X-Budgero-Protocol": str(SYNC_PROTOCOL_VERSION),
        },
        params={"space_id": space_id},
        timeout=180,
    )
    client._raise(resp)
    meta = BlobMeta(
        space_id=space_id,
        database_version=_parse_int_header(resp.headers, "X-Database-Version"),
        mutation_version=_parse_int_header(resp.headers, "X-Mutation-Version"),
        key_version=_parse_int_header(resp.headers, "X-Encryption-Key-Version", 1),
        data_format_version=_parse_int_header(
            resp.headers, "X-Data-Format-Version", SNAPSHOT_DATA_FORMAT_VERSION
        ),
        content_hash=(resp.headers.get("X-Database-Hash") or "").strip().lower(),
    )
    # Validate key parses as 32-byte space key; envelope passphrase is the
    # Base64/hex string exported from Settings → Push API (not raw bytes).
    client.require_space_key()
    key_str = (os.environ.get("BNAB_BUDGET_KEY") or "").strip().strip('"').strip("'")
    if not key_str:
        raise RuntimeError("BNAB_BUDGET_KEY missing")
    sqlite_bytes = decrypt_workspace_blob(resp.content, key_str)
    return sqlite_bytes, meta


def upload_workspace(
    client: BnabClient,
    sqlite_bytes: bytes,
    meta: BlobMeta,
    *,
    out_of_band: bool = True,
) -> dict[str, Any]:
    key_str = (os.environ.get("BNAB_BUDGET_KEY") or "").strip().strip('"').strip("'")
    encrypted = encrypt_workspace_blob(sqlite_bytes, key_str)
    headers = {
        **client._auth_headers(),
        "Content-Type": "application/octet-stream",
        "X-Data-Format-Version": str(SNAPSHOT_DATA_FORMAT_VERSION),
        "X-Budgero-Protocol": str(SYNC_PROTOCOL_VERSION),
        "X-Database-Version": str(meta.database_version),
        "X-Encryption-Key-Version": str(meta.key_version),
        "X-Mutation-Version": str(meta.mutation_version),
    }
    if out_of_band:
        headers["X-Out-Of-Band"] = "1"
    resp = client.session.post(
        client._url("/api/v1/database/blob"),
        headers=headers,
        params={"space_id": meta.space_id},
        data=encrypted,
        timeout=300,
    )
    client._raise(resp)
    return resp.json() if resp.content else {"ok": True}


def _open_db(sqlite_bytes: bytes) -> tuple[sqlite3.Connection, Path]:
    fd, path_str = tempfile.mkstemp(suffix=".db")
    os.close(fd)
    path = Path(path_str)
    path.write_bytes(sqlite_bytes)
    con = sqlite3.connect(str(path))
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys = ON")
    return con, path


def _require_one(con: sqlite3.Connection, sql: str, args: tuple[Any, ...], what: str) -> sqlite3.Row:
    row = con.execute(sql, args).fetchone()
    if not row:
        raise RuntimeError(f"{what} not found")
    return row


def ensure_label(con: sqlite3.Connection, budget_id: int, name: str, color: str) -> tuple[int, bool]:
    color_n = color.strip().upper()
    if not color_n.startswith("#"):
        color_n = "#" + color_n
    if len(color_n) != 7:
        raise ValueError("label color must be #RRGGBB")
    existing = con.execute(
        "SELECT ID, Color FROM labels WHERE BudgetID = ? AND Name = ? COLLATE NOCASE",
        (budget_id, name.strip()),
    ).fetchone()
    if existing:
        if str(existing["Color"]).upper() != color_n:
            con.execute(
                "UPDATE labels SET Color = ?, UpdatedAt = datetime('now') WHERE ID = ?",
                (color_n, existing["ID"]),
            )
        return int(existing["ID"]), False
    cur = con.execute(
        "INSERT INTO labels (BudgetID, Name, Color) VALUES (?, ?, ?)",
        (budget_id, name.strip(), color_n),
    )
    return int(cur.lastrowid), True


def ensure_category(
    con: sqlite3.Connection,
    budget_id: int,
    name: str,
    *,
    group_name: str = "WANTS",
) -> tuple[int, bool]:
    """Return (category_id, created). Creates under group_name when missing."""
    existing = con.execute(
        "SELECT ID FROM categories WHERE BudgetID = ? AND Name = ? COLLATE NOCASE",
        (budget_id, name.strip()),
    ).fetchone()
    if existing:
        return int(existing["ID"]), False
    group = _require_one(
        con,
        "SELECT ID FROM category_groups WHERE BudgetID = ? AND Name = ? COLLATE NOCASE",
        (budget_id, group_name),
        f"category group {group_name!r}",
    )
    group_id = int(group["ID"])
    max_pos = con.execute(
        "SELECT COALESCE(MAX(Position), -1) AS m FROM categories WHERE CategoryGroupID = ?",
        (group_id,),
    ).fetchone()["m"]
    cur = con.execute(
        """
        INSERT INTO categories (
          Name, Note, CategoryGroupID, BudgetID,
          ExcludeFromBudgetPace, Position, FundingPriority
        ) VALUES (?, '', ?, ?, 0, ?, 3)
        """,
        (name.strip(), group_id, budget_id, int(max_pos) + 1),
    )
    return int(cur.lastrowid), True


def _rule_payload(
    *,
    account_id: Optional[int],
    memo_contains: str,
    category_id: Optional[int],
    label_id: Optional[int],
) -> tuple[str, str]:
    conditions: list[dict[str, Any]] = [
        {
            "field": "memo",
            "operator": "contains",
            "value": memo_contains,
            "options": {"caseSensitive": False},
        },
    ]
    if account_id is not None:
        conditions.append(
            {
                "field": "account",
                "operator": "is",
                "value": str(account_id),
                "join": "and",
            }
        )
    actions: list[dict[str, Any]] = []
    if category_id is not None:
        actions.append({"type": "category.set", "payload": {"categoryId": category_id}})
    if label_id is not None:
        actions.append({"type": "label.set", "payload": {"labelId": label_id}})
    if not actions:
        raise ValueError("rule needs at least a category or label action")
    return json.dumps(conditions, separators=(",", ":")), json.dumps(
        actions, separators=(",", ":")
    )


def ensure_rule(
    con: sqlite3.Connection,
    *,
    budget_id: int,
    name: str,
    description: str,
    account_id: Optional[int],
    memo_contains: str,
    category_id: Optional[int],
    label_id: Optional[int],
) -> tuple[int, bool, bool]:
    """Return (rule_id, created, updated)."""
    conditions_json, actions_json = _rule_payload(
        account_id=account_id,
        memo_contains=memo_contains,
        category_id=category_id,
        label_id=label_id,
    )
    existing = con.execute(
        "SELECT ID, ConditionsJSON, ActionsJSON, Enabled, Mode FROM transaction_rules "
        "WHERE BudgetID = ? AND Name = ?",
        (budget_id, name),
    ).fetchone()
    if existing:
        same = (
            existing["ConditionsJSON"] == conditions_json
            and existing["ActionsJSON"] == actions_json
            and int(existing["Enabled"]) == 1
            and existing["Mode"] == "continuous"
        )
        if same:
            return int(existing["ID"]), False, False
        con.execute(
            """
            UPDATE transaction_rules
            SET Description = ?, ConditionsJSON = ?, ActionsJSON = ?,
                Mode = 'continuous', Enabled = 1, UpdatedAt = datetime('now')
            WHERE ID = ?
            """,
            (description, conditions_json, actions_json, existing["ID"]),
        )
        return int(existing["ID"]), False, True
    cur = con.execute(
        """
        INSERT INTO transaction_rules (
          BudgetID, Name, Description, ConditionsJSON, ActionsJSON,
          Mode, Enabled, OneTimeConsumed, RunOrder, LastRunAt
        ) VALUES (?, ?, ?, ?, ?, 'continuous', 1, 0, 0, NULL)
        """,
        (budget_id, name, description, conditions_json, actions_json),
    )
    return int(cur.lastrowid), True, False


def apply_rule_to_matching(
    con: sqlite3.Connection,
    *,
    budget_id: int,
    account_id: Optional[int],
    memo_contains: str,
    category_id: Optional[int],
    label_id: Optional[int],
) -> tuple[int, int]:
    """Set category and/or label on matching txs. Returns (matched, updated)."""
    needle = f"%{memo_contains}%"
    account_clause = "AND AccountID = ?" if account_id is not None else ""
    account_params: tuple[Any, ...] = (account_id,) if account_id is not None else ()
    matched = con.execute(
        f"""
        SELECT COUNT(*) AS c FROM transactions
        WHERE BudgetID = ?
          {account_clause}
          AND IFNULL(Memo, '') LIKE ? COLLATE NOCASE
        """,
        (budget_id, *account_params, needle),
    ).fetchone()["c"]
    if category_id is not None and label_id is not None:
        cur = con.execute(
            f"""
            UPDATE transactions
            SET CategoryID = ?, LabelID = ?
            WHERE BudgetID = ?
              {account_clause}
              AND IFNULL(Memo, '') LIKE ? COLLATE NOCASE
              AND (IFNULL(CategoryID, -1) != ? OR IFNULL(LabelID, -1) != ?)
            """,
            (
                category_id,
                label_id,
                budget_id,
                *account_params,
                needle,
                category_id,
                label_id,
            ),
        )
    elif category_id is not None:
        cur = con.execute(
            f"""
            UPDATE transactions
            SET CategoryID = ?
            WHERE BudgetID = ?
              {account_clause}
              AND IFNULL(Memo, '') LIKE ? COLLATE NOCASE
              AND IFNULL(CategoryID, -1) != ?
            """,
            (category_id, budget_id, *account_params, needle, category_id),
        )
    elif label_id is not None:
        cur = con.execute(
            f"""
            UPDATE transactions
            SET LabelID = ?
            WHERE BudgetID = ?
              {account_clause}
              AND IFNULL(Memo, '') LIKE ? COLLATE NOCASE
              AND IFNULL(LabelID, -1) != ?
            """,
            (label_id, budget_id, *account_params, needle, label_id),
        )
    else:
        raise ValueError("apply needs at least a category or label")
    return int(matched), int(cur.rowcount)


def _parse_memo_account_rule(
    conditions_json: str, actions_json: str
) -> Optional[tuple[Optional[int], str, Optional[int], Optional[int]]]:
    """Parse our memo/account rules into (account_id, memo, category_id, label_id)."""
    try:
        conditions = json.loads(conditions_json)
        actions = json.loads(actions_json)
    except json.JSONDecodeError:
        return None
    if not isinstance(conditions, list) or not isinstance(actions, list):
        return None

    memo: Optional[str] = None
    account_id: Optional[int] = None
    for cond in conditions:
        if not isinstance(cond, dict):
            return None
        field_name = cond.get("field")
        operator = cond.get("operator")
        if field_name == "memo" and operator == "contains":
            memo = str(cond.get("value") or "")
        elif field_name == "account" and operator == "is":
            try:
                account_id = int(cond.get("value"))
            except (TypeError, ValueError):
                return None
        else:
            return None
    if not memo:
        return None

    category_id: Optional[int] = None
    label_id: Optional[int] = None
    for action in actions:
        if not isinstance(action, dict):
            return None
        action_type = action.get("type")
        payload = action.get("payload") or {}
        if action_type == "category.set":
            try:
                category_id = int(payload.get("categoryId"))
            except (TypeError, ValueError):
                return None
        elif action_type == "label.set":
            try:
                label_id = int(payload.get("labelId"))
            except (TypeError, ValueError):
                return None
        else:
            return None
    if category_id is None and label_id is None:
        return None
    return account_id, memo, category_id, label_id


def apply_all_continuous_rules(
    client: BnabClient,
    *,
    space_id: Optional[str] = None,
    budget_id: Optional[int] = None,
    dry_run: bool = False,
) -> RulesApplyAllResult:
    """Re-apply every enabled continuous memo/account rule to matching transactions."""
    sqlite_bytes, meta = download_workspace(client, space_id=space_id)
    con, path = _open_db(sqlite_bytes)
    notes: list[str] = []
    per_rule: list[dict[str, Any]] = []
    try:
        if budget_id is None:
            budget_id = int(
                _require_one(con, "SELECT ID FROM budgets ORDER BY ID LIMIT 1", (), "budget")[
                    "ID"
                ]
            )
        rows = con.execute(
            """
            SELECT ID, Name, ConditionsJSON, ActionsJSON, RunOrder
            FROM transaction_rules
            WHERE BudgetID = ?
              AND Enabled = 1
              AND Mode = 'continuous'
            ORDER BY RunOrder ASC, ID ASC
            """,
            (budget_id,),
        ).fetchall()

        matched_total = updated_total = applied = skipped = 0
        for row in rows:
            parsed = _parse_memo_account_rule(row["ConditionsJSON"], row["ActionsJSON"])
            if parsed is None:
                skipped += 1
                per_rule.append(
                    {
                        "rule_id": int(row["ID"]),
                        "name": row["Name"],
                        "skipped": True,
                        "reason": "unsupported conditions/actions",
                    }
                )
                continue
            account_id, memo, category_id, label_id = parsed
            matched, updated = apply_rule_to_matching(
                con,
                budget_id=budget_id,
                account_id=account_id,
                memo_contains=memo,
                category_id=category_id,
                label_id=label_id,
            )
            applied += 1
            matched_total += matched
            updated_total += updated
            per_rule.append(
                {
                    "rule_id": int(row["ID"]),
                    "name": row["Name"],
                    "memo_contains": memo,
                    "account_id": account_id,
                    "category_id": category_id,
                    "label_id": label_id,
                    "matched": matched,
                    "updated": updated,
                }
            )

        con.commit()
        con.close()
        new_bytes = path.read_bytes()

        uploaded = False
        new_version = None
        if dry_run:
            notes.append("dry-run: blob not uploaded")
        else:
            client.login()
            result = upload_workspace(client, new_bytes, meta, out_of_band=True)
            uploaded = True
            if isinstance(result, dict) and result.get("version") is not None:
                new_version = int(result["version"])
            notes.append("upload ok")

        return RulesApplyAllResult(
            space_id=meta.space_id,
            budget_id=budget_id,
            rules_total=len(rows),
            rules_applied=applied,
            rules_skipped=skipped,
            matched_transactions=matched_total,
            updated_transactions=updated_total,
            uploaded=uploaded,
            new_database_version=new_version,
            notes=notes,
            per_rule=per_rule,
        )
    finally:
        try:
            con.close()
        except Exception:  # noqa: BLE001
            pass
        path.unlink(missing_ok=True)


def ensure_memo_account_rule(
    client: BnabClient,
    *,
    memo_contains: str,
    category_name: Optional[str] = None,
    label_name: Optional[str] = None,
    account_name: Optional[str] = None,
    label_color: str = "#22AA44",
    category_group: str = "WANTS",
    rule_name: Optional[str] = None,
    description: Optional[str] = None,
    space_id: Optional[str] = None,
    budget_id: Optional[int] = None,
    apply_existing: bool = True,
    dry_run: bool = False,
) -> RuleEnsureResult:
    """Download blob, ensure optional label+rule, optionally recategorize matches, upload."""
    if not category_name and not label_name:
        raise ValueError("provide --category and/or --label")
    sqlite_bytes, meta = download_workspace(client, space_id=space_id)
    con, path = _open_db(sqlite_bytes)
    notes: list[str] = []
    try:
        if budget_id is None:
            budget_id = int(
                _require_one(con, "SELECT ID FROM budgets ORDER BY ID LIMIT 1", (), "budget")[
                    "ID"
                ]
            )
        account_id: Optional[int] = None
        if account_name:
            account = _require_one(
                con,
                "SELECT ID, Name FROM accounts WHERE Name = ? COLLATE NOCASE",
                (account_name,),
                f"account {account_name!r}",
            )
            account_id = int(account["ID"])
        category_id: Optional[int] = None
        category_created = False
        if category_name:
            category_id, category_created = ensure_category(
                con, budget_id, category_name, group_name=category_group
            )
        label_id: Optional[int] = None
        label_created = False
        if label_name:
            label_id, label_created = ensure_label(con, budget_id, label_name, label_color)
        scope = account_name or "any account"
        action_bits: list[str] = []
        if category_name:
            action_bits.append(category_name)
        if label_name:
            action_bits.append(label_name)
        action_summary = " / ".join(action_bits)
        name = rule_name or f"{scope} {memo_contains} → {action_summary}"
        if category_name and label_name:
            desc = description or (
                f"{scope} memos containing {memo_contains} get "
                f"{category_name} category and {label_name} label"
            )
        elif category_name:
            desc = description or (
                f"{scope} memos containing {memo_contains} get {category_name} category"
            )
        else:
            desc = description or (
                f"{scope} memos containing {memo_contains} get {label_name} label"
            )
        rule_id, rule_created, rule_updated = ensure_rule(
            con,
            budget_id=budget_id,
            name=name,
            description=desc,
            account_id=account_id,
            memo_contains=memo_contains,
            category_id=category_id,
            label_id=label_id,
        )
        matched = updated = 0
        if apply_existing:
            matched, updated = apply_rule_to_matching(
                con,
                budget_id=budget_id,
                account_id=account_id,
                memo_contains=memo_contains,
                category_id=category_id,
                label_id=label_id,
            )
        con.commit()
        con.close()
        new_bytes = path.read_bytes()

        uploaded = False
        new_version = None
        if dry_run:
            notes.append("dry-run: blob not uploaded")
        else:
            client.login()
            result = upload_workspace(client, new_bytes, meta, out_of_band=True)
            uploaded = True
            if isinstance(result, dict) and result.get("version") is not None:
                new_version = int(result["version"])
            notes.append(
                "upload ok"
                if uploaded
                else "upload skipped"
            )

        return RuleEnsureResult(
            space_id=meta.space_id,
            budget_id=budget_id,
            account_id=account_id,
            category_id=category_id,
            category_created=category_created,
            label_id=label_id,
            label_created=label_created,
            rule_id=rule_id,
            rule_created=rule_created,
            rule_updated=rule_updated,
            matched_transactions=matched,
            updated_transactions=updated,
            uploaded=uploaded,
            new_database_version=new_version,
            notes=notes,
        )
    finally:
        try:
            con.close()
        except Exception:  # noqa: BLE001
            pass
        path.unlink(missing_ok=True)
