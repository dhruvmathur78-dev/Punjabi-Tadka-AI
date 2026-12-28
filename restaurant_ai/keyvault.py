"""Encrypt restaurant owners' own API keys at rest (Update 7).

Preferred: Fernet from ``cryptography`` (pinned in requirements-api.txt)
when ENCRYPTION_KEY is a valid Fernet key. Fallback (local dev / library
missing): authenticated encryption built from stdlib HMAC-SHA256 —
encrypt-then-MAC with a random nonce; the key is derived from
ENCRYPTION_KEY. Without ENCRYPTION_KEY a clearly-labelled DEV-ONLY secret
is used so local testing works; production MUST set ENCRYPTION_KEY, or
anyone with the database file could decrypt keys. Plain keys are never
stored, logged, or returned to a browser.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import logging
import os
import secrets

logger = logging.getLogger(__name__)
_DEV_SECRET = "restaurant-ai-local-dev-only-change-me"


def _master_secret() -> str:
    secret = (os.getenv("ENCRYPTION_KEY") or "").strip()
    if not secret:
        logger.warning(
            "ENCRYPTION_KEY is not set: using the local DEV-ONLY secret for "
            "API-key encryption. Set ENCRYPTION_KEY before real restaurants."
        )
        return _DEV_SECRET
    return secret


def mask_secret(secret: str) -> str:
    secret = str(secret or "")
    return f"••••{secret[-4:]}" if len(secret) >= 4 else "••••"


def _fernet():
    try:
        from cryptography.fernet import Fernet

        return Fernet(_master_secret().encode())
    except Exception:
        return None


def encrypt_secret(plain: str) -> str:
    fernet = _fernet()
    if fernet is not None and os.getenv("ENCRYPTION_KEY"):
        return "fernet:" + fernet.encrypt(plain.encode()).decode()
    key = hashlib.sha256(_master_secret().encode()).digest()
    nonce = secrets.token_bytes(16)
    data = plain.encode()
    stream = b""
    counter = 0
    while len(stream) < len(data):
        stream += hmac.new(key, nonce + counter.to_bytes(4, "big"),
                           hashlib.sha256).digest()
        counter += 1
    cipher = bytes(a ^ b for a, b in zip(data, stream))
    tag = hmac.new(key, b"tag" + nonce + cipher, hashlib.sha256).digest()
    return "std1:" + base64.urlsafe_b64encode(nonce + tag + cipher).decode()


def decrypt_secret(stored: str) -> str:
    if stored.startswith("fernet:"):
        fernet = _fernet()
        if fernet is None:
            raise ValueError("Cannot decrypt API key: cryptography/ENCRYPTION_KEY missing.")
        return fernet.decrypt(stored[len("fernet:"):].encode()).decode()
    if not stored.startswith("std1:"):
        raise ValueError("Unknown encrypted key format.")
    raw = base64.urlsafe_b64decode(stored[len("std1:"):].encode())
    nonce, tag, cipher = raw[:16], raw[16:48], raw[48:]
    key = hashlib.sha256(_master_secret().encode()).digest()
    expected = hmac.new(key, b"tag" + nonce + cipher, hashlib.sha256).digest()
    if not hmac.compare_digest(tag, expected):
        raise ValueError("Encrypted API key failed its integrity check.")
    stream = b""
    counter = 0
    while len(stream) < len(cipher):
        stream += hmac.new(key, nonce + counter.to_bytes(4, "big"),
                           hashlib.sha256).digest()
        counter += 1
    return bytes(a ^ b for a, b in zip(cipher, stream)).decode()
