"""Point live Budgero LLM settings at the BNAB Cursor OpenAI gateway."""

from __future__ import annotations

import sqlite3
import sys
from pathlib import Path

from client import BnabClient
from workspace import _open_db, download_workspace, upload_workspace

GATEWAY_URL = "https://bnab.top/cursor-openai/v1"
PROVIDER = "openai-compatible"
DEFAULT_MODEL = "composer-2.5"


def upsert_llm_settings(con: sqlite3.Connection) -> dict:
    row = con.execute(
        "SELECT ID, BudgetID, Enabled, Provider, EndpointURL, TextModel, VisionModel, "
        "length(ApiKey) AS ApiKeyLen FROM llm_settings ORDER BY ID LIMIT 1"
    ).fetchone()

    if row is None:
        budget = con.execute("SELECT ID FROM budgets ORDER BY ID LIMIT 1").fetchone()
        if budget is None:
            raise RuntimeError("No budget row found")
        budget_id = int(budget["ID"])
        con.execute(
            """
            INSERT INTO llm_settings
              (BudgetID, Enabled, Provider, EndpointURL, ApiKey, TextModel, VisionModel, ContextLength)
            VALUES (?, 1, ?, ?, '', ?, ?, NULL)
            """,
            (budget_id, PROVIDER, GATEWAY_URL, DEFAULT_MODEL, DEFAULT_MODEL),
        )
        return {
            "action": "insert",
            "budget_id": budget_id,
            "provider": PROVIDER,
            "endpoint": GATEWAY_URL,
            "api_key_set": False,
            "text_model": DEFAULT_MODEL,
            "vision_model": DEFAULT_MODEL,
        }

    budget_id = int(row["BudgetID"])
    text_model = (row["TextModel"] or "").strip() or DEFAULT_MODEL
    vision_model = (row["VisionModel"] or "").strip() or text_model
    previous_provider = row["Provider"]
    if text_model in ("", "test") or previous_provider == "cursor":
        text_model = DEFAULT_MODEL
    if vision_model in ("", "test") or previous_provider == "cursor":
        vision_model = text_model

    con.execute(
        """
        UPDATE llm_settings
        SET Enabled = 1,
            Provider = ?,
            EndpointURL = ?,
            TextModel = ?,
            VisionModel = ?,
            UpdatedAt = datetime('now')
        WHERE BudgetID = ?
        """,
        (PROVIDER, GATEWAY_URL, text_model, vision_model, budget_id),
    )
    return {
        "action": "update",
        "budget_id": budget_id,
        "provider": PROVIDER,
        "endpoint": GATEWAY_URL,
        "api_key_set": bool(row["ApiKeyLen"]),
        "text_model": text_model,
        "vision_model": vision_model,
        "previous_provider": previous_provider,
        "previous_endpoint": row["EndpointURL"],
    }


def main() -> int:
    dry_run = "--dry-run" in sys.argv
    client = BnabClient()
    client.login()
    sqlite_bytes, meta = download_workspace(client)
    con, path = _open_db(sqlite_bytes)
    path = Path(path)
    try:
        summary = upsert_llm_settings(con)
        con.commit()
        print(summary)
        if dry_run:
            print("dry-run: blob not uploaded")
            return 0
        sqlite_out = path.read_bytes()
        uploaded = upload_workspace(client, sqlite_out, meta)
        print(
            {
                "uploaded": True,
                "result_keys": sorted(uploaded.keys()) if isinstance(uploaded, dict) else type(uploaded).__name__,
            }
        )
        if not summary.get("api_key_set"):
            print("note: ApiKey empty — paste your Cursor API key in Settings → AI Assistant")
        return 0
    finally:
        try:
            con.close()
        except Exception:
            pass
        path.unlink(missing_ok=True)


if __name__ == "__main__":
    raise SystemExit(main())
