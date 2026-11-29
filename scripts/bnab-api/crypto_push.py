"""AES-256-GCM framing for Budgero Push API payloads.

Wire format (matches packages/runtime MutationEncryption + /api/v1/push/spec):
  Base64( salt[32] || iv[12] || ciphertext||tag )
where salt = SHA-256(space_key_bytes).
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
from typing import Any

from cryptography.hazmat.primitives.ciphers.aead import AESGCM


def parse_space_key(raw: str) -> bytes:
    """Accept Base64 (32 bytes) or hex (64 chars)."""
    text = (raw or "").strip()
    if not text:
        raise ValueError("BNAB_BUDGET_KEY is empty")

    # Hex
    if len(text) == 64 and all(c in "0123456789abcdefABCDEF" for c in text):
        key = bytes.fromhex(text)
        if len(key) != 32:
            raise ValueError("hex key must decode to 32 bytes")
        return key

    # Base64 (standard or urlsafe)
    pad = "=" * (-len(text) % 4)
    for decoder in (base64.b64decode, base64.urlsafe_b64decode):
        try:
            key = decoder(text + pad)
            if len(key) == 32:
                return key
        except Exception:
            continue

    raise ValueError(
        "BNAB_BUDGET_KEY must be Base64 or hex encoding of the 32-byte space key"
    )


def encrypt_mutation(space_key: bytes, payload: dict[str, Any]) -> str:
    if len(space_key) != 32:
        raise ValueError("space key must be 32 bytes")
    salt = hashlib.sha256(space_key).digest()
    iv = os.urandom(12)
    aes = AESGCM(space_key)
    plaintext = json.dumps(payload, separators=(",", ":"), ensure_ascii=False).encode(
        "utf-8"
    )
    ciphertext = aes.encrypt(iv, plaintext, None)  # includes 16-byte tag
    blob = salt + iv + ciphertext
    return base64.b64encode(blob).decode("ascii")


def decrypt_mutation(space_key: bytes, encrypted_b64: str) -> dict[str, Any]:
    if len(space_key) != 32:
        raise ValueError("space key must be 32 bytes")
    data = base64.b64decode(encrypted_b64)
    if len(data) < 32 + 12 + 16:
        raise ValueError("encrypted payload too short")
    salt, iv, ciphertext = data[:32], data[32:44], data[44:]
    expect = hashlib.sha256(space_key).digest()
    if salt != expect:
        raise ValueError("salt mismatch: wrong space key")
    aes = AESGCM(space_key)
    plaintext = aes.decrypt(iv, ciphertext, None)
    return json.loads(plaintext.decode("utf-8"))
