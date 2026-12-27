"""Admin login for Restaurant AI.

Roles:
- ``super_admin``: the owner (Dhruv). Can manage every restaurant and create
  a separate login for each restaurant admin.
- ``restaurant_admin``: linked to exactly one ``restaurant_id``. Can edit only
  that restaurant.

Passwords are never stored as plain text. Each password is stored as a
PBKDF2-HMAC-SHA256 hash with its own random salt.

Update 1 stores users in ``data/admin_users.json``. That file is listed in
``.gitignore`` and must never be committed to GitHub. Before real restaurants
use the product, users should move to a proper database/auth service.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import secrets
import threading
import time
from pathlib import Path
from typing import Any

from restaurant_ai.security_log import hash_identifier, log_security_event
from restaurant_ai.totp import (
    generate_recovery_codes,
    generate_secret,
    hash_recovery_code,
    otpauth_uri,
    verify_recovery_code,
    verify_totp,
)

BASE_DIR = Path(__file__).resolve().parent.parent
USERS_FILE = BASE_DIR / "data" / "admin_users.json"

SUPER_ADMIN = "super_admin"
RESTAURANT_ADMIN = "restaurant_admin"
ITERATIONS = 600_000
MIN_PASSWORD_LENGTH = 12
MAX_FAILED_LOGINS = 5
LOCKOUT_SECONDS = 15 * 60
_LOCK = threading.Lock()
_COMMON_PASSWORDS = {
    "password", "password123", "password1234", "12345678", "123456789012",
    "qwerty123", "qwerty123456", "letmein12345", "admin1234567",
}


def validate_new_password(password: str, username: str = "") -> None:
    """Policy for NEW/changed passwords. Existing logins are unaffected."""
    if len(password) < MIN_PASSWORD_LENGTH:
        raise ValueError(
            f"Password must be at least {MIN_PASSWORD_LENGTH} characters. "
            "A short phrase of a few words works well."
        )
    if len(password) > 256:
        raise ValueError("Password is too long.")
    if not password.strip() or password.lower() == username.lower() or password.lower() in _COMMON_PASSWORDS:
        raise ValueError("Please choose a stronger password.")


def hash_password(password: str) -> str:
    """Hash a password with a fresh random salt."""

    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), salt, ITERATIONS
    )
    return f"pbkdf2_sha256${ITERATIONS}${salt.hex()}${digest.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    try:
        algorithm, iterations, salt_hex, digest_hex = stored_hash.split("$", 3)
        if algorithm != "pbkdf2_sha256" or not 1 <= int(iterations) <= 2_000_000:
            return False
        candidate = hashlib.pbkdf2_hmac(
            "sha256",
            password.encode("utf-8"),
            bytes.fromhex(salt_hex),
            int(iterations),
        )
    except (ValueError, TypeError):
        return False
    return hmac.compare_digest(candidate.hex(), digest_hex)


def load_users(path: Path = USERS_FILE) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    with path.open("r", encoding="utf-8") as file:
        data = json.load(file)
    if not isinstance(data, dict) or not isinstance(data.get("users"), list) or not data["users"]:
        raise ValueError("Admin users file exists but is invalid. Please repair it before login/setup.")
    users = data["users"]
    for user in users:
        if not isinstance(user, dict) or not user.get("username") or not user.get("password_hash") or user.get("role") not in {SUPER_ADMIN, RESTAURANT_ADMIN}:
            raise ValueError("Admin users file contains an invalid user record.")
    return users


def save_users(users: list[dict[str, Any]], path: Path = USERS_FILE) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with _LOCK:
        tmp = path.with_suffix(path.suffix + ".tmp")
        with tmp.open("w", encoding="utf-8") as file:
            json.dump({"users": users}, file, indent=2, ensure_ascii=False)
            file.write("\n")
        try:
            os.chmod(tmp, 0o600)
        except OSError:
            pass
        tmp.replace(path)


def normalize_username(username: str) -> str:
    return username.strip().lower()


def create_user(
    users: list[dict[str, Any]],
    username: str,
    password: str,
    role: str,
    restaurant_id: str | None = None,
) -> dict[str, Any]:
    """Create one admin user. Raises ValueError with a user-friendly message."""

    username = normalize_username(username)
    if len(username) < 3 or len(username) > 64:
        raise ValueError("Username must be 3-64 characters.")
    if not all(char.isalnum() or char in "._-" for char in username):
        raise ValueError("Username can contain only letters, numbers, dot, underscore, and hyphen.")
    validate_new_password(password, username)
    if role not in {SUPER_ADMIN, RESTAURANT_ADMIN}:
        raise ValueError("Unknown admin role.")
    if role == RESTAURANT_ADMIN and not restaurant_id:
        raise ValueError("A restaurant admin must be linked to one restaurant.")
    if any(normalize_username(user.get("username", "")) == username for user in users):
        raise ValueError("That username is already taken. Please choose another.")

    user = {
        "username": username,
        "password_hash": hash_password(password),
        "role": role,
        "restaurant_id": restaurant_id if role == RESTAURANT_ADMIN else None,
        "session_version": 1,
        "must_change_password": role == RESTAURANT_ADMIN,
        "failed_login_count": 0,
        "locked_until": 0,
        "totp_enabled": False,
    }
    users.append(user)
    return user


def _find_user(users: list[dict[str, Any]], username: str) -> dict[str, Any] | None:
    username = normalize_username(username)
    for user in users:
        if normalize_username(user.get("username", "")) == username:
            return user
    return None


def _session_user(user: dict[str, Any]) -> dict[str, Any]:
    return {
        "username": user["username"],
        "role": user["role"],
        "restaurant_id": user.get("restaurant_id"),
        "session_version": int(user.get("session_version") or 1),
        "must_change_password": bool(user.get("must_change_password")),
        "totp_enabled": bool(user.get("totp_enabled")),
    }


def _register_failure(user: dict[str, Any], now: float) -> None:
    count = int(user.get("failed_login_count") or 0) + 1
    user["failed_login_count"] = count
    if count >= MAX_FAILED_LOGINS:
        user["locked_until"] = now + LOCKOUT_SECONDS
        user["failed_login_count"] = 0
        log_security_event(
            "auth_lockout", user=hash_identifier(user.get("username", "")),
            lockout_seconds=LOCKOUT_SECONDS,
        )


def authenticate_detailed(
    users: list[dict[str, Any]],
    username: str,
    password: str,
    totp_code: str | None = None,
    now: float | None = None,
) -> tuple[dict[str, Any] | None, str]:
    """Login with lockout + optional TOTP.

    Returns ``(session_user, "ok")`` or ``(None, reason)`` where reason is
    ``invalid``, ``locked`` or ``mfa_required``/``mfa_invalid``. The caller
    MUST persist ``users`` after every attempt (success or failure) so the
    lockout counter and one-time recovery codes survive restarts.
    Existing passwords shorter than the new policy still log in.
    """
    now = time.time() if now is None else now
    if len(password) > 256:
        return None, "invalid"
    user = _find_user(users, username)
    if user is None:
        # Timing-safe: spend the same hashing time as a real check.
        verify_password(password, "pbkdf2_sha256$600000$" + "00" * 16 + "$" + "00" * 32)
        log_security_event("auth_failure", user=hash_identifier(username), reason="unknown_user")
        return None, "invalid"
    locked_until = float(user.get("locked_until") or 0)
    if locked_until > now:
        # Still verify (timing), but never accept while locked.
        verify_password(password, user.get("password_hash", ""))
        log_security_event("auth_failure", user=hash_identifier(username), reason="locked")
        return None, "locked"
    if not verify_password(password, user.get("password_hash", "")):
        _register_failure(user, now)
        log_security_event("auth_failure", user=hash_identifier(username), reason="bad_password")
        return None, "locked" if float(user.get("locked_until") or 0) > now else "invalid"
    if user.get("totp_enabled"):
        code = (totp_code or "").strip()
        if not code:
            return None, "mfa_required"
        if verify_totp(user.get("totp_secret", ""), code, at_time=now):
            pass
        else:
            hashes = list(user.get("recovery_code_hashes") or [])
            matched = next((h for h in hashes if verify_recovery_code(code, h)), None)
            if matched is None:
                _register_failure(user, now)
                log_security_event("auth_failure", user=hash_identifier(username), reason="bad_mfa")
                return None, "locked" if float(user.get("locked_until") or 0) > now else "mfa_invalid"
            hashes.remove(matched)  # recovery codes are one-time
            user["recovery_code_hashes"] = hashes
            log_security_event("auth_recovery_code_used", user=hash_identifier(username),
                               remaining=len(hashes))
    user["failed_login_count"] = 0
    user["locked_until"] = 0
    log_security_event("auth_success", user=hash_identifier(username), role=user.get("role"))
    return _session_user(user), "ok"


def authenticate(
    users: list[dict[str, Any]], username: str, password: str,
    totp_code: str | None = None, now: float | None = None,
) -> dict[str, Any] | None:
    """Return the safe session user (without the hash), or None."""
    session, _reason = authenticate_detailed(users, username, password, totp_code, now)
    return session


def begin_totp_enrollment(users: list[dict[str, Any]], username: str) -> tuple[str, str]:
    """Create a pending TOTP secret. Returns (secret, otpauth_uri).

    MFA turns on only after :func:`confirm_totp_enrollment` verifies a code
    from the authenticator app, so a typo cannot lock the admin out.
    """
    user = _find_user(users, username)
    if user is None:
        raise ValueError("User not found.")
    secret = generate_secret()
    user["totp_pending_secret"] = secret
    return secret, otpauth_uri(secret, user["username"])


def confirm_totp_enrollment(
    users: list[dict[str, Any]], username: str, code: str, now: float | None = None
) -> list[str]:
    """Verify enrolment, enable MFA, return one-time recovery codes (once)."""
    user = _find_user(users, username)
    if user is None or not user.get("totp_pending_secret"):
        raise ValueError("Start MFA setup first.")
    if not verify_totp(user["totp_pending_secret"], code, at_time=now):
        raise ValueError("That code did not match. Check the app and try again.")
    user["totp_secret"] = user.pop("totp_pending_secret")
    user["totp_enabled"] = True
    codes = generate_recovery_codes()
    user["recovery_code_hashes"] = [hash_recovery_code(c) for c in codes]
    user["session_version"] = int(user.get("session_version") or 1) + 1
    log_security_event("auth_mfa_enabled", user=hash_identifier(username))
    return codes


def disable_totp(
    users: list[dict[str, Any]], username: str, password: str, code: str,
    now: float | None = None,
) -> None:
    """Disable MFA; requires the password AND a current/recovery code."""
    user = _find_user(users, username)
    if user is None or not verify_password(password, user.get("password_hash", "")):
        raise ValueError("Current password is wrong.")
    if user.get("totp_enabled"):
        ok = verify_totp(user.get("totp_secret", ""), code, at_time=now) or any(
            verify_recovery_code(code, h) for h in user.get("recovery_code_hashes") or []
        )
        if not ok:
            raise ValueError("Enter a valid authenticator or recovery code to disable MFA.")
    for key in ("totp_secret", "totp_pending_secret", "recovery_code_hashes"):
        user.pop(key, None)
    user["totp_enabled"] = False
    user["session_version"] = int(user.get("session_version") or 1) + 1
    log_security_event("auth_mfa_disabled", user=hash_identifier(username))


def change_password(
    users: list[dict[str, Any]],
    username: str,
    current_password: str,
    new_password: str,
) -> None:
    validate_new_password(new_password, username)
    if len(current_password) > 256:
        raise ValueError("Password is too long.")
    if new_password == current_password:
        raise ValueError("New password must be different from the current password.")
    user = _find_user(users, username)
    if user is None:
        raise ValueError("User not found.")
    if not verify_password(current_password, user.get("password_hash", "")):
        raise ValueError("Current password is wrong.")
    user["password_hash"] = hash_password(new_password)
    user["session_version"] = int(user.get("session_version") or 1) + 1
    user["must_change_password"] = False
    user["failed_login_count"] = 0
    user["locked_until"] = 0


def can_manage_restaurant(user: dict[str, Any] | None, restaurant_id: str) -> bool:
    """The permission rule used by the Admin Panel."""

    if not user:
        return False
    if user.get("role") == SUPER_ADMIN:
        return True
    return (
        user.get("role") == RESTAURANT_ADMIN
        and user.get("restaurant_id") == restaurant_id
    )
