"""Apply reviewed cluster decisions via Push updateByRef (Push-origin rows).

Blob-only import rows cannot be updated through Push (no message_id). Those
are reported separately — see README for the @budgero/core recategorize path.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional

from client import BnabClient


@dataclass
class ApplyPlan:
    push_updates: list[dict[str, Any]] = field(default_factory=list)
    blob_only: list[dict[str, Any]] = field(default_factory=list)
    skipped_clusters: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "push_updates": self.push_updates,
            "blob_only": self.blob_only,
            "skipped_clusters": self.skipped_clusters,
            "errors": self.errors,
            "counts": {
                "push_updates": len(self.push_updates),
                "blob_only": len(self.blob_only),
                "skipped_clusters": len(self.skipped_clusters),
                "errors": len(self.errors),
            },
        }


def load_review(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def build_apply_plan(review: dict[str, Any]) -> ApplyPlan:
    plan = ApplyPlan()
    for cluster in review.get("clusters") or []:
        key = cluster.get("payee_key") or "?"
        if cluster.get("skip"):
            plan.skipped_clusters.append(key)
            continue
        cat_id = cluster.get("appliedCategoryId")
        cat_name = cluster.get("appliedCategoryName")
        if cat_id in (None, "", 0, "0") and not cat_name:
            plan.errors.append(f"{key}: no appliedCategoryId/Name (set skip=true to ignore)")
            continue
        # Prefer numeric category id for Push fields
        fields: dict[str, Any] = {}
        if cat_id not in (None, "", "0", 0):
            try:
                fields["categoryId"] = int(cat_id)
            except (TypeError, ValueError):
                fields["categoryId"] = cat_id
        else:
            plan.errors.append(
                f"{key}: appliedCategoryName={cat_name!r} but Push needs categoryId; "
                "resolve id from workspace categories"
            )
            continue

        for tx in cluster.get("transactions") or []:
            mid = tx.get("message_id")
            entry = {
                "payee_key": key,
                "tx_id": tx.get("id"),
                "date": tx.get("date"),
                "payee": tx.get("payee"),
                "amount": tx.get("amount"),
                "fields": fields,
                "message_id": mid,
            }
            if mid:
                plan.push_updates.append(entry)
            else:
                plan.blob_only.append(entry)
    return plan


def apply_plan(
    plan: ApplyPlan,
    *,
    client: Optional[BnabClient] = None,
    dry_run: bool = True,
) -> dict[str, Any]:
    results: list[dict[str, Any]] = []
    for item in plan.push_updates:
        mid = item["message_id"]
        fields = item["fields"]
        if dry_run:
            results.append({"dry_run": True, "message_id": mid, "fields": fields})
            continue
        if client is None:
            raise RuntimeError("client required when dry_run=False")
        try:
            resp = client.push_update_by_ref(str(mid), fields)
            results.append({"ok": True, "message_id": mid, "response": resp})
        except Exception as exc:  # noqa: BLE001 — collect per-row failures
            results.append({"ok": False, "message_id": mid, "error": str(exc)})

    return {
        "dry_run": dry_run,
        "applied": results,
        "blob_only_count": len(plan.blob_only),
        "blob_only_note": (
            "These rows have no Push message_id. Apply categories via Budgero UI, "
            "or decrypt the workspace blob and call @budgero/core recategorizeTransaction "
            "then sync — see README.md § Blob-only apply."
        ),
        "blob_only_sample": plan.blob_only[:20],
        "plan": plan.to_dict(),
    }
