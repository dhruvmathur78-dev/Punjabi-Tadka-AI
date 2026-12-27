"""Optional TOTP MFA for admin logins (RFC 6238, standard library only).

Each admin may enrol an authenticator app (Google Authenticator, Authy,
1Password, ...). The shared secret lives in the gitignored
``data/admin_users.json`` next to the password hash. That file is protected
only by filesystem permissions (0600) — before real restaurants depend on
this, secrets should move to a database with encryption at rest / KMS.
Recovery codes are stored only as PBKDF2 hashes and each works once.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
import struct
import time
from urllib.parse import quote

PERIOD_SECONDS = 30
DIGITS = 6


def generate_secret() -> str:
    """160-bit base32 secret, the size authenticator apps expect."""
    return base64.b32encode(secrets.token_bytes(20)).decode("ascii").rstrip("=")


def _hotp(secret: str, counter: int) -> str:
    padded = secret.strip().upper().replace(" ", "")
    padded += "=" * (-len(padded) % 8)
    key = base64.b32decode(padded)
    digest = hmac.new(key, struct.pack(">Q", counter), hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    binary = struct.unpack(">I", digest[offset:offset + 4])[0] & 0x7FFFFFFF
    return str(binary % (10 ** DIGITS)).zfill(DIGITS)


def totp_code(secret: str, at_time: float | None = None) -> str:
    return _hotp(secret, int((time.time() if at_time is None else at_time) // PERIOD_SECONDS))


def verify_totp(secret: str, code: str, at_time: float | None = None, window: int = 1) -> bool:
    """Timing-safe check allowing +/- ``window`` steps for clock drift."""
    candidate = "".join(str(code or "").split())
    if not secret or len(candidate) != DIGITS or not candidate.isdigit():
        return False
    counter = int((time.time() if at_time is None else at_time) // PERIOD_SECONDS)
    matched = False
    for step in range(counter - window, counter + window + 1):
        try:
            expected = _hotp(secret, step)
        except (ValueError, TypeError):
            return False
        if hmac.compare_digest(expected, candidate):
            matched = True
    return matched


def otpauth_uri(secret: str, username: str, issuer: str = "Restaurant AI") -> str:
    label = quote(f"{issuer}:{username}")
    return (
        f"otpauth://totp/{label}?secret={secret}"
        f"&issuer={quote(issuer)}&algorithm=SHA1&digits={DIGITS}&period={PERIOD_SECONDS}"
    )


def generate_recovery_codes(count: int = 8) -> list[str]:
    return [
        f"{secrets.token_hex(2)}-{secrets.token_hex(2)}-{secrets.token_hex(2)}"
        for _ in range(count)
    ]


def hash_recovery_code(code: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac(
        "sha256", code.strip().lower().encode("utf-8"), salt, 100_000
    )
    return f"pbkdf2_sha256$100000${salt.hex()}${digest.hex()}"


def verify_recovery_code(code: str, stored_hash: str) -> bool:
    try:
        algorithm, iterations, salt_hex, digest_hex = stored_hash.split("$", 3)
        if algorithm != "pbkdf2_sha256" or not 1 <= int(iterations) <= 2_000_000:
            return False
        candidate = hashlib.pbkdf2_hmac(
            "sha256", code.strip().lower().encode("utf-8"),
            bytes.fromhex(salt_hex), int(iterations),
        )
    except (ValueError, TypeError):
        return False
    return hmac.compare_digest(candidate.hex(), digest_hex)
