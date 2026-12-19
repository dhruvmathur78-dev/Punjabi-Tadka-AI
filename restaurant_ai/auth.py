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
from pathlib import Path
from typing import Any

BASE_DIR = Path(__file__).resolve().parent.parent
USERS_FILE = BASE_DIR / "data" / "admin_users.json"

SUPER_ADMIN = "super_admin"
RESTAURANT_ADMIN = "restaurant_admin"
ITERATIONS = 600_000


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
        if algorithm != "pbkdf2_sha256":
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
    users = data.get("users", []) if isinstance(data, dict) else []
    return users if isinstance(users, list) else []


def save_users(users: list[dict[str, Any]], path: Path = USERS_FILE) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as file:
        json.dump({"users": users}, file, indent=2, ensure_ascii=False)
        file.write("\n")
    # Best effort: only the file owner should read password hashes.
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass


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
    if len(username) < 3:
        raise ValueError("Username must be at least 3 characters.")
    if len(password) < 8:
        raise ValueError("Password must be at least 8 characters.")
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
    }
    users.append(user)
    return user


def authenticate(
    users: list[dict[str, Any]], username: str, password: str
) -> dict[str, Any] | None:
    """Return the safe session user (without the hash), or None."""

    username = normalize_username(username)
    for user in users:
        if normalize_username(user.get("username", "")) == username:
            if verify_password(password, user.get("password_hash", "")):
                return {
                    "username": user["username"],
                    "role": user["role"],
                    "restaurant_id": user.get("restaurant_id"),
                }
            return None
    return None


def change_password(
    users: list[dict[str, Any]],
    username: str,
    current_password: str,
    new_password: str,
) -> None:
    if len(new_password) < 8:
        raise ValueError("New password must be at least 8 characters.")
    username = normalize_username(username)
    for user in users:
        if normalize_username(user.get("username", "")) == username:
            if not verify_password(current_password, user.get("password_hash", "")):
                raise ValueError("Current password is wrong.")
            user["password_hash"] = hash_password(new_password)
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
