"""Thin HTTP client for self-hosted Budgero (bnab.top) APIs."""
from __future__ import annotations

import json
import os
import uuid
from pathlib import Path
from typing import Any, Optional

import requests

from crypto_push import encrypt_mutation, parse_space_key

DEFAULT_BASE = "https://bnab.top"
SCRIPT_DIR = Path(__file__).resolve().parent
DATA_DIR = SCRIPT_DIR / "data"
MESSAGE_LOG = DATA_DIR / "message_ids.jsonl"


def load_dotenv(path: Optional[Path] = None) -> None:
    env_path = path or (SCRIPT_DIR / ".env")
    if not env_path.is_file():
        return
    for line in env_path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        os.environ.setdefault(key, value)


class BnabClient:
    def __init__(
        self,
        base_url: Optional[str] = None,
        username: Optional[str] = None,
        password: Optional[str] = None,
        budget_key: Optional[str] = None,
        push_token: Optional[str] = None,
    ) -> None:
        load_dotenv()
        self.base_url = (base_url or os.environ.get("BNAB_BASE_URL") or DEFAULT_BASE).rstrip(
            "/"
        )
        self.username = username or os.environ.get("BNAB_USERNAME") or os.environ.get(
            "BNAB_EMAIL"
        )
        self.password = password or os.environ.get("BNAB_PASSWORD")
        key_raw = budget_key or os.environ.get("BNAB_BUDGET_KEY") or ""
        self._space_key: Optional[bytes] = parse_space_key(key_raw) if key_raw else None
        self.push_token = push_token or os.environ.get("BNAB_PUSH_TOKEN")
        self.jwt: Optional[str] = None
        self.session = requests.Session()
        self.session.headers.update({"Accept": "application/json"})

    def _url(self, path: str) -> str:
        if not path.startswith("/"):
            path = "/" + path
        return self.base_url + path

    def _raise(self, resp: requests.Response) -> None:
        if resp.ok:
            return
        detail = resp.text[:500]
        raise RuntimeError(f"HTTP {resp.status_code} {resp.request.method} {resp.url}: {detail}")

    # --- Auth (JWT) ---

    def login(self) -> str:
        if not self.username or not self.password:
            raise RuntimeError("BNAB_USERNAME and BNAB_PASSWORD are required")
        resp = self.session.post(
            self._url("/api/v1/auth/local/login"),
            json={"username": self.username, "password": self.password},
            timeout=30,
        )
        self._raise(resp)
        data = resp.json()
        token = data.get("token")
        if not token:
            raise RuntimeError("login response missing token")
        self.jwt = token
        return token

    def _auth_headers(self) -> dict[str, str]:
        if not self.jwt:
            self.login()
        assert self.jwt
        return {"Authorization": f"Bearer {self.jwt}"}

    def health(self) -> dict[str, Any]:
        resp = self.session.get(self._url("/api/v1/health"), timeout=15)
        self._raise(resp)
        return resp.json()

    def list_budget_spaces(self) -> list[dict[str, Any]]:
        resp = self.session.get(
            self._url("/api/v1/budget-spaces"),
            headers=self._auth_headers(),
            timeout=30,
        )
        self._raise(resp)
        data = resp.json()
        if isinstance(data, list):
            return data
        return data.get("spaces") or data.get("items") or []

    # --- Push token ---

    def push_token_status(self) -> dict[str, Any]:
        # Live route is GET /api/v1/push/token (JWT). /push/token/status 404s.
        resp = self.session.get(
            self._url("/api/v1/push/token"),
            headers=self._auth_headers(),
            timeout=30,
        )
        self._raise(resp)
        return resp.json()

    def generate_push_token(self) -> dict[str, Any]:
        resp = self.session.post(
            self._url("/api/v1/push/token"),
            headers=self._auth_headers(),
            timeout=30,
        )
        self._raise(resp)
        data = resp.json()
        token = data.get("token") or data.get("Token")
        if token:
            self.push_token = token
            self._persist_push_token(token)
        return data

    def ensure_push_token(self, regenerate: bool = False) -> str:
        if self.push_token and not regenerate:
            return self.push_token
        status = self.push_token_status()
        has_token = bool(status.get("hasToken") or status.get("has_token") or status.get("token"))
        enabled = status.get("isEnabled", status.get("is_enabled", True))
        if has_token and enabled and not regenerate:
            # Token value is only returned on generate/regenerate
            if self.push_token:
                return self.push_token
            raise RuntimeError(
                "Push token exists on server but BNAB_PUSH_TOKEN is unset. "
                "Set it in .env or run: python cli.py push-token --regenerate "
                "(this invalidates the previous token)."
            )
        data = self.generate_push_token()
        token = data.get("token") or data.get("Token")
        if not token:
            raise RuntimeError(f"generate push token failed: {data}")
        return token

    def _persist_push_token(self, token: str) -> None:
        """Write BNAB_PUSH_TOKEN into .env if present, else data/push_token.txt."""
        env_path = SCRIPT_DIR / ".env"
        if env_path.is_file():
            lines = env_path.read_text(encoding="utf-8").splitlines()
            out: list[str] = []
            found = False
            for line in lines:
                if line.startswith("BNAB_PUSH_TOKEN="):
                    out.append(f"BNAB_PUSH_TOKEN={token}")
                    found = True
                else:
                    out.append(line)
            if not found:
                out.append(f"BNAB_PUSH_TOKEN={token}")
            env_path.write_text("\n".join(out) + "\n", encoding="utf-8")
            os.environ["BNAB_PUSH_TOKEN"] = token
            return
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        (DATA_DIR / "push_token.txt").write_text(token + "\n", encoding="utf-8")

    def push_info(self) -> dict[str, Any]:
        # GET /push/info is JWT-protected (management). Only POST /push uses the
        # Push API bearer token.
        resp = self.session.get(
            self._url("/api/v1/push/info"),
            headers=self._auth_headers(),
            timeout=30,
        )
        self._raise(resp)
        return resp.json()

    def push_spec(self) -> dict[str, Any]:
        resp = self.session.get(self._url("/api/v1/push/spec"), timeout=30)
        self._raise(resp)
        return resp.json()

    # --- Push mutations ---

    def require_space_key(self) -> bytes:
        if not self._space_key:
            raise RuntimeError("BNAB_BUDGET_KEY is required for encrypting push payloads")
        return self._space_key

    def push_mutation(
        self,
        operation: str,
        args: dict[str, Any],
        message_id: Optional[str] = None,
        *,
        format_version: int = 2,
        log_meta: Optional[dict[str, Any]] = None,
    ) -> dict[str, Any]:
        """Encrypt `{op, args, v}` and POST with top-level message_id (live /push/spec)."""
        mid = message_id or str(uuid.uuid4())
        payload = {"op": operation, "args": args, "v": format_version}
        encrypted = encrypt_mutation(self.require_space_key(), payload)
        token = self.ensure_push_token()
        resp = self.session.post(
            self._url("/api/v1/push"),
            headers={
                "Authorization": f"Bearer {token}",
                "Content-Type": "application/json",
            },
            json={"encrypted_payload": encrypted, "message_id": mid},
            timeout=30,
        )
        self._raise(resp)
        result = resp.json() if resp.content else {"ok": True}
        self.append_message_log(
            {
                "message_id": mid,
                "operation": operation,
                "args": args,
                **(log_meta or {}),
            }
        )
        if isinstance(result, dict):
            result.setdefault("message_id", mid)
        return result if isinstance(result, dict) else {"result": result, "message_id": mid}

    @staticmethod
    def amount_to_inflow_outflow(amount: int) -> tuple[int, int]:
        """Signed milliunits → (inflow, outflow) as required by Push transactions.add."""
        if amount >= 0:
            return amount, 0
        return 0, abs(amount)

    def push_add_transaction(
        self,
        *,
        budget_id: int,
        account_id: int,
        category_id: int,
        date: str,
        amount: int,
        payee: str = "",
        memo: str = "",
        cleared: bool = False,
        message_id: Optional[str] = None,
    ) -> dict[str, Any]:
        inflow, outflow = self.amount_to_inflow_outflow(amount)
        args = {
            "budgetId": budget_id,
            "accountId": account_id,
            "categoryId": category_id,
            "date": date,
            "inflow": inflow,
            "outflow": outflow,
            "payee": payee,
            "memo": memo,
            "cleared": cleared,
        }
        return self.push_mutation(
            "transactions.add",
            args,
            message_id=message_id,
            log_meta={"payee": payee, "date": date, "amount": amount},
        )

    def push_update_by_ref(
        self, message_id: str, fields: dict[str, Any]
    ) -> dict[str, Any]:
        # New message_id for the update push; original add id is args.messageId
        return self.push_mutation(
            "transactions.updateByRef",
            {"messageId": message_id, "fields": fields},
            message_id=str(uuid.uuid4()),
            log_meta={"ref_message_id": message_id, "fields": fields},
        )

    def push_delete_by_ref(self, message_id: str) -> dict[str, Any]:
        return self.push_mutation(
            "transactions.deleteByRef",
            {"messageId": message_id},
            message_id=str(uuid.uuid4()),
            log_meta={"ref_message_id": message_id},
        )

    # --- Queue (JWT) ---

    def get_queue(self, space_id: Optional[str] = None) -> dict[str, Any]:
        params = {}
        if space_id:
            params["space_id"] = space_id
        resp = self.session.get(
            self._url("/api/v1/push/queue"),
            headers=self._auth_headers(),
            params=params,
            timeout=30,
        )
        self._raise(resp)
        return resp.json()

    def ack_queue_item(self, item_id: str) -> dict[str, Any]:
        resp = self.session.post(
            self._url(f"/api/v1/push/queue/{item_id}/ack"),
            headers=self._auth_headers(),
            timeout=30,
        )
        self._raise(resp)
        return resp.json() if resp.content else {"ok": True}

    def queue_stats(self) -> dict[str, Any]:
        # Live route is GET /api/v1/push/stats (JWT). /push/queue/stats 404s.
        resp = self.session.get(
            self._url("/api/v1/push/stats"),
            headers=self._auth_headers(),
            timeout=30,
        )
        self._raise(resp)
        return resp.json()

    # --- Blob ---

    def download_blob(self, space_id: str, dest: Path) -> Path:
        resp = self.session.get(
            self._url(f"/api/v1/database/blob/{space_id}"),
            headers=self._auth_headers(),
            timeout=120,
        )
        self._raise(resp)
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(resp.content)
        return dest

    # --- Message log ---

    @staticmethod
    def append_message_log(entry: dict[str, Any]) -> None:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        with MESSAGE_LOG.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(entry, ensure_ascii=False) + "\n")

    @staticmethod
    def load_message_log() -> list[dict[str, Any]]:
        if not MESSAGE_LOG.is_file():
            return []
        rows: list[dict[str, Any]] = []
        for line in MESSAGE_LOG.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line:
                continue
            rows.append(json.loads(line))
        return rows

    @staticmethod
    def find_message_id_for_tx(
        *,
        payee: str,
        date: str,
        amount: int,
        log: Optional[list[dict[str, Any]]] = None,
    ) -> Optional[str]:
        """Best-effort match of a tx to a Push-origin message_id."""
        entries = log if log is not None else BnabClient.load_message_log()
        payee_n = (payee or "").strip().casefold()
        for e in reversed(entries):
            if e.get("operation") != "transactions.add":
                continue
            if str(e.get("date") or "") != str(date):
                continue
            if int(e.get("amount") or 0) != int(amount):
                continue
            if (e.get("payee") or "").strip().casefold() != payee_n:
                continue
            mid = e.get("message_id")
            if mid:
                return str(mid)
        return None
