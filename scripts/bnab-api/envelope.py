"""Budgero BGE1 envelope + LZ4 framing for workspace blobs."""
from __future__ import annotations

import os

import lz4.frame
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC

ENVELOPE_MAGIC = b"BGE1"
ENVELOPE_VERSION = 2
ENVELOPE_KEK_ITERATIONS = 600_000


def _u16(n: int) -> bytes:
    return bytes([(n >> 8) & 0xFF, n & 0xFF])


def _u32(n: int) -> bytes:
    return bytes([(n >> 24) & 0xFF, (n >> 16) & 0xFF, (n >> 8) & 0xFF, n & 0xFF])


def _ru16(data: bytes, offset: int) -> int:
    return (data[offset] << 8) | data[offset + 1]


def _ru32(data: bytes, offset: int) -> int:
    return (
        (data[offset] << 24)
        | (data[offset + 1] << 16)
        | (data[offset + 2] << 8)
        | data[offset + 3]
    )


def decrypt_envelope(data: bytes, passphrase: str) -> bytes:
    if len(data) < 16 or data[:4] != ENVELOPE_MAGIC:
        raise ValueError("not a BGE1 envelope")
    offset = 4
    version = data[offset]
    offset += 1
    if version != ENVELOPE_VERSION:
        raise ValueError(f"unsupported envelope version {version}")
    iterations = _ru32(data, offset)
    offset += 4
    salt_len = _ru16(data, offset)
    offset += 2
    salt = data[offset : offset + salt_len]
    offset += salt_len
    kek_iv_len = data[offset]
    offset += 1
    kek_iv = data[offset : offset + kek_iv_len]
    offset += kek_iv_len
    enc_dek_len = _ru16(data, offset)
    offset += 2
    enc_dek = data[offset : offset + enc_dek_len]
    offset += enc_dek_len
    data_iv_len = data[offset]
    offset += 1
    data_iv = data[offset : offset + data_iv_len]
    offset += data_iv_len
    ciphertext = data[offset:]

    kek = PBKDF2HMAC(
        algorithm=hashes.SHA256(),
        length=32,
        salt=salt,
        iterations=iterations,
    ).derive(passphrase.encode("utf-8"))
    dek = AESGCM(kek).decrypt(kek_iv, enc_dek, None)
    return AESGCM(dek).decrypt(data_iv, ciphertext, None)


def encrypt_envelope(plaintext: bytes, passphrase: str) -> bytes:
    salt = os.urandom(16)
    kek_iv = os.urandom(12)
    data_iv = os.urandom(12)
    dek = os.urandom(32)
    kek = PBKDF2HMAC(
        algorithm=hashes.SHA256(),
        length=32,
        salt=salt,
        iterations=ENVELOPE_KEK_ITERATIONS,
    ).derive(passphrase.encode("utf-8"))
    enc_dek = AESGCM(kek).encrypt(kek_iv, dek, None)
    ciphertext = AESGCM(dek).encrypt(data_iv, plaintext, None)
    return b"".join(
        [
            ENVELOPE_MAGIC,
            bytes([ENVELOPE_VERSION]),
            _u32(ENVELOPE_KEK_ITERATIONS),
            _u16(len(salt)),
            salt,
            bytes([len(kek_iv)]),
            kek_iv,
            _u16(len(enc_dek)),
            enc_dek,
            bytes([len(data_iv)]),
            data_iv,
            ciphertext,
        ]
    )


def decrypt_workspace_blob(encrypted: bytes, passphrase: str) -> bytes:
    """Decrypt BGE1 then LZ4-decompress to SQLite bytes."""
    inner = decrypt_envelope(encrypted, passphrase)
    if inner.startswith(b"SQLite format 3"):
        return inner
    try:
        return lz4.frame.decompress(inner)
    except Exception as exc:  # noqa: BLE001
        raise ValueError(f"LZ4 decompress failed: {exc}") from exc


def encrypt_workspace_blob(sqlite_bytes: bytes, passphrase: str) -> bytes:
    """LZ4-compress SQLite then wrap in BGE1 (matches live Budgero uploads)."""
    if not sqlite_bytes.startswith(b"SQLite format 3"):
        raise ValueError("payload is not a SQLite database")
    compressed = lz4.frame.compress(sqlite_bytes)
    return encrypt_envelope(compressed, passphrase)
