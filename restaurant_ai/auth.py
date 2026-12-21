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
from pathlib import Path
from typing import Any

BASE_DIR = Path(__file__).resolve().parent.parent
USERS_FILE = BASE_DIR / "data" / "admin_users.json"

SUPER_ADMIN = "super_admin"
RESTAURANT_ADMIN = "restaurant_admin"
ITERATIONS = 600_000
_LOCK = threading.Lock()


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
    if not password.strip() or password.lower() == username or password.lower() in {"password", "password123", "12345678", "qwerty123"}:
        raise ValueError("Please choose a stronger password.")
    if len(password) < 8:
        raise ValueError("Password must be at least 8 characters.")
    if len(password) > 256:
        raise ValueError("Password is too long.")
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
    }
    users.append(user)
    return user


def authenticate(
    users: list[dict[str, Any]], username: str, password: str
) -> dict[str, Any] | None:
    """Return the safe session user (without the hash), or None."""

    if len(password) > 256:
        return None
    username = normalize_username(username)
    for user in users:
        if normalize_username(user.get("username", "")) == username:
            if verify_password(password, user.get("password_hash", "")):
                return {
                    "username": user["username"],
                    "role": user["role"],
                    "restaurant_id": user.get("restaurant_id"),
                    "session_version": int(user.get("session_version") or 1),
                    "must_change_password": bool(user.get("must_change_password")),
                }
            return None
    verify_password(password, "pbkdf2_sha256$600000$" + "00" * 16 + "$" + "00" * 32)
    return None


def change_password(
    users: list[dict[str, Any]],
    username: str,
    current_password: str,
    new_password: str,
) -> None:
    if len(new_password) < 8:
        raise ValueError("New password must be at least 8 characters.")
    if len(new_password) > 256 or len(current_password) > 256:
        raise ValueError("Password is too long.")
    if new_password == current_password:
        raise ValueError("New password must be different from the current password.")
    username = normalize_username(username)
    for user in users:
        if normalize_username(user.get("username", "")) == username:
            if not verify_password(current_password, user.get("password_hash", "")):
                raise ValueError("Current password is wrong.")
            user["password_hash"] = hash_password(new_password)
            user["session_version"] = int(user.get("session_version") or 1) + 1
            user["must_change_password"] = False
            return
    raise ValueError("User not found.")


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
