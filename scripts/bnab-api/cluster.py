"""Sort / export / cluster helpers for Budgero transactions.

Reads from a local decrypted workspace SQLite (.db) or a Budgero CSV export.
Never talks to the server directly — pair with client.py for blob download.
"""
from __future__ import annotations

import csv
import json
import re
import sqlite3
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Iterable, Optional

# Card / terminal noise often left in bank memos (avoid eating merchant words)
_NOISE_RE = re.compile(
    r"""
    \b(?:POS|ATM|CARD|TERMINAL|NR|REF|AUTH)\s*[:#]\s*\S+
    | \b(?:POS|ATM)\b
    | \bCARD\s*(?:NR|NO|NUM)?\s*[:#]?\s*\S+
    | \b\d{4}(?:[*\sXx·•-]{2,}|[*Xx]{2,})\d{2,4}\b
    | \b\d{8,}\b
    """,
    re.IGNORECASE | re.VERBOSE,
)
_WS_RE = re.compile(r"\s+")


def normalize_payee(text: str) -> str:
    s = (text or "").upper()
    s = _NOISE_RE.sub(" ", s)
    s = re.sub(r"\bTERMINAL\b", " ", s)
    s = re.sub(r"[^A-Z0-9 &./'-]+", " ", s)
    # Drop leftover pure digit tokens (auth/ref leftovers)
    s = re.sub(r"\b\d{4,}\b", " ", s)
    s = _WS_RE.sub(" ", s).strip()
    return s


def parse_amount_to_milliunits(raw: Any) -> int:
    """CSV amounts may be decimal currency; SQLite stores milliunits."""
    if raw is None or raw == "":
        return 0
    if isinstance(raw, int):
        return raw
    s = str(raw).strip().replace(" ", "").replace(",", ".")
    if not s:
        return 0
    # Already milliunits-looking integer string without decimal
    if re.fullmatch(r"-?\d+", s) and abs(int(s)) > 10000:
        # Heuristic: treat large ints as milliunits only when from SQLite path
        return int(s)
    try:
        return int(round(float(s) * 1000))
    except ValueError:
        return 0


@dataclass
class TxRow:
    id: str
    date: str
    payee: str
    memo: str
    amount: int  # milliunits
    account_id: str
    account_name: str
    category_id: str
    category_name: str
    budget_id: str = ""
    source: str = "unknown"  # csv | sqlite
    message_id: Optional[str] = None  # filled later from Push log

    @property
    def payee_key(self) -> str:
        return normalize_payee(self.payee or self.memo)

    def is_uncategorized(self) -> bool:
        name = (self.category_name or "").strip().casefold()
        if name and name != "uncategorized":
            return False
        cid = self.category_id
        if cid in ("", "0", "None", None) or name in ("", "uncategorized"):
            return True
        return False


def load_from_csv(path: Path) -> list[TxRow]:
    """Accept Budgero export or bank-import style CSV."""
    text = path.read_text(encoding="utf-8-sig")
    sample = text[:4096]
    dialect = csv.Sniffer().sniff(sample, delimiters=",;\t")
    reader = csv.DictReader(text.splitlines(), dialect=dialect)
    rows: list[TxRow] = []
    for i, r in enumerate(reader):
        # Normalize keys
        lower = { (k or "").strip().casefold(): (v or "").strip() for k, v in r.items() }

        def pick(*names: str) -> str:
            for n in names:
                if n.casefold() in lower:
                    return lower[n.casefold()]
            return ""

        date = pick("Date", "date")
        payee = pick("Payee", "payee", "Description", "description")
        memo = pick("Memo", "memo", "Notes", "notes")
        amount_raw = pick("Amount", "amount")
        if not amount_raw:
            debit = pick("Debit", "debit", "Uit")
            credit = pick("Credit", "credit", "In")
            if debit:
                amount_raw = f"-{debit}" if not debit.startswith("-") else debit
            elif credit:
                amount_raw = credit
        cat = pick("Category", "category")
        cat_id = pick("CategoryID", "categoryId", "category_id")
        acct = pick("Account", "account")
        acct_id = pick("AccountID", "accountId", "account_id")
        tx_id = pick("ID", "Id", "id") or f"csv-{i}"
        budget_id = pick("BudgetID", "budgetId", "budget_id")
        amount = parse_amount_to_milliunits(amount_raw)
        # CSV export amounts are usually currency units, not milliunits
        if amount_raw and re.search(r"[.,]", amount_raw):
            amount = int(round(float(amount_raw.replace(" ", "").replace(",", ".")) * 1000))
        elif amount_raw and re.fullmatch(r"-?\d+", amount_raw.replace(" ", "")):
            # Whole number without decimal → treat as currency units
            amount = int(amount_raw.replace(" ", "")) * 1000

        rows.append(
            TxRow(
                id=tx_id,
                date=date,
                payee=payee,
                memo=memo,
                amount=amount,
                account_id=acct_id,
                account_name=acct,
                category_id=cat_id,
                category_name=cat or ("Uncategorized" if not cat_id else cat),
                budget_id=budget_id,
                source="csv",
            )
        )
    return rows


def load_from_sqlite(path: Path) -> list[TxRow]:
    """Read transactions from a decrypted Budgero workspace SQLite file."""
    con = sqlite3.connect(str(path))
    con.row_factory = sqlite3.Row
    try:
        # Discover columns (schema evolves)
        cols = {
            r[1]
            for r in con.execute("PRAGMA table_info(transactions)").fetchall()
        }
        if not cols:
            raise RuntimeError(f"no transactions table in {path}")

        has_payee = "Payee" in cols
        has_memo = "Memo" in cols
        cat_join = """
            LEFT JOIN categories c ON c.ID = t.CategoryID
        """
        acct_join = """
            LEFT JOIN accounts a ON a.ID = t.AccountID
        """
        payee_expr = "t.Payee" if has_payee else "''"
        memo_expr = "t.Memo" if has_memo else "''"
        sql = f"""
            SELECT
              t.ID AS id,
              t.Date AS date,
              {payee_expr} AS payee,
              {memo_expr} AS memo,
              t.Amount AS amount,
              t.AccountID AS account_id,
              COALESCE(a.Name, '') AS account_name,
              t.CategoryID AS category_id,
              COALESCE(c.Name, 'Uncategorized') AS category_name,
              t.BudgetID AS budget_id
            FROM transactions t
            {acct_join}
            {cat_join}
            WHERE (t.TransferID IS NULL OR t.TransferID = '')
            ORDER BY t.Date DESC, t.ID DESC
        """
        rows: list[TxRow] = []
        for r in con.execute(sql):
            rows.append(
                TxRow(
                    id=str(r["id"]),
                    date=str(r["date"] or ""),
                    payee=str(r["payee"] or ""),
                    memo=str(r["memo"] or ""),
                    amount=int(r["amount"] or 0),
                    account_id=str(r["account_id"] or ""),
                    account_name=str(r["account_name"] or ""),
                    category_id=str(r["category_id"] or ""),
                    category_name=str(r["category_name"] or "Uncategorized"),
                    budget_id=str(r["budget_id"] or ""),
                    source="sqlite",
                )
            )
        return rows
    finally:
        con.close()


def load_transactions(path: Path) -> list[TxRow]:
    suf = path.suffix.lower()
    if suf in (".db", ".sqlite", ".sqlite3"):
        return load_from_sqlite(path)
    if suf in (".csv", ".tsv", ".txt"):
        return load_from_csv(path)
    raise ValueError(f"unsupported input: {path} (use .db or .csv)")


def filter_txs(
    rows: Iterable[TxRow],
    *,
    account: Optional[str] = None,
    month: Optional[str] = None,
    payee: Optional[str] = None,
    amount_min: Optional[int] = None,
    amount_max: Optional[int] = None,
    uncategorized_only: bool = False,
) -> list[TxRow]:
    out: list[TxRow] = []
    payee_q = (payee or "").casefold()
    account_q = (account or "").casefold()
    for t in rows:
        if uncategorized_only and not t.is_uncategorized():
            continue
        if account_q and account_q not in t.account_name.casefold() and account_q != t.account_id:
            continue
        if month:
            if not (t.date or "").startswith(month):
                continue
        if payee_q:
            blob = f"{t.payee} {t.memo}".casefold()
            if payee_q not in blob and payee_q not in t.payee_key.casefold():
                continue
        if amount_min is not None and t.amount < amount_min:
            continue
        if amount_max is not None and t.amount > amount_max:
            continue
        out.append(t)
    return out


def export_uncategorized(rows: list[TxRow]) -> list[dict[str, Any]]:
    return [
        {
            "id": t.id,
            "date": t.date,
            "payee": t.payee,
            "memo": t.memo,
            "amount": t.amount,
            "amount_currency": round(t.amount / 1000, 3),
            "account_id": t.account_id,
            "account_name": t.account_name,
            "category_id": t.category_id,
            "category_name": t.category_name,
            "budget_id": t.budget_id,
            "payee_key": t.payee_key,
            "source": t.source,
        }
        for t in rows
        if t.is_uncategorized()
    ]


def build_cluster_review(rows: list[TxRow]) -> dict[str, Any]:
    """Group uncategorized txs by normalized payee; suggest category from history."""
    categorized = [t for t in rows if not t.is_uncategorized()]
    uncategorized = [t for t in rows if t.is_uncategorized()]

    # payee_key -> Counter of (category_id, category_name)
    history: dict[str, Counter] = defaultdict(Counter)
    name_by_id: dict[str, str] = {}
    for t in categorized:
        key = t.payee_key
        if not key:
            continue
        cid = t.category_id or ""
        cname = t.category_name or ""
        if not cid and not cname:
            continue
        history[key][(cid, cname)] += 1
        if cid:
            name_by_id[cid] = cname

    clusters: list[dict[str, Any]] = []
    by_key: dict[str, list[TxRow]] = defaultdict(list)
    for t in uncategorized:
        by_key[t.payee_key or "(empty)"].append(t)

    for key, txs in sorted(by_key.items(), key=lambda kv: (-len(kv[1]), kv[0])):
        counts = history.get(key) or Counter()
        suggestion = None
        applied_id = None
        applied_name = None
        if counts:
            (cid, cname), n = counts.most_common(1)[0]
            suggestion = {
                "categoryId": cid or None,
                "categoryName": cname,
                "matchCount": n,
                "confidence": round(n / sum(counts.values()), 3),
            }
            applied_name = cname
            # Push updateByRef needs a numeric categoryId; CSV name-only hints stay null
            if cid not in ("", "0", None):
                applied_id = cid
        clusters.append(
            {
                "payee_key": key,
                "count": len(txs),
                "sample_payees": sorted({t.payee for t in txs if t.payee})[:5],
                "suggestion": suggestion,
                # User edits appliedCategoryId / appliedCategoryName before apply
                "appliedCategoryId": applied_id,
                "appliedCategoryName": applied_name,
                "skip": False,
                "transactions": [
                    {
                        "id": t.id,
                        "date": t.date,
                        "payee": t.payee,
                        "memo": t.memo,
                        "amount": t.amount,
                        "account_id": t.account_id,
                        "account_name": t.account_name,
                        "budget_id": t.budget_id,
                        "source": t.source,
                        "message_id": t.message_id,
                    }
                    for t in sorted(txs, key=lambda x: (x.date, x.id))
                ],
            }
        )

    return {
        "generated_at": datetime.utcnow().isoformat() + "Z",
        "totals": {
            "transactions": len(rows),
            "uncategorized": len(uncategorized),
            "clusters": len(clusters),
            "with_suggestion": sum(1 for c in clusters if c.get("suggestion")),
        },
        "clusters": clusters,
        "instructions": (
            "Review each cluster. Set appliedCategoryId/Name, or skip=true. "
            "For Push-origin rows (message_id set), apply-clusters uses "
            "transactions.updateByRef. Blob-only import rows need the "
            "recategorizeTransaction path documented in README.md."
        ),
    }


def write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def write_csv(path: Path, rows: list[dict[str, Any]], fieldnames: Optional[list[str]] = None) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if not rows:
        path.write_text("", encoding="utf-8")
        return
    fields = fieldnames or list(rows[0].keys())
    with path.open("w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)


def attach_message_ids(rows: list[TxRow], message_log: list[dict[str, Any]]) -> None:
    from client import BnabClient

    for t in rows:
        mid = BnabClient.find_message_id_for_tx(
            payee=t.payee, date=t.date, amount=t.amount, log=message_log
        )
        t.message_id = mid
