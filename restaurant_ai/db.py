"""Update 7 database layer: self-service restaurants (SQLite locally).

SQLite (stdlib) is the local/dev database. The same tables are provided for
Postgres/Supabase in ``docs/supabase_schema.sql``; set ``DATABASE_URL`` at
deploy time and swap the connection layer there (see DEPLOYMENT.md). On a
host without a persistent disk, SQLite data can reset on restart, so real
tenants need the Postgres step first.

Tables: owners (restaurant owners + Dhruv super admin), restaurants,
api_keys (encrypted), sessions (hashed tokens), usage counters.
Passwords: PBKDF2 hashes (restaurant_ai.auth). API keys: encrypted at rest
(restaurant_ai.keyvault), never returned by any function here in plain form
except ``decrypt_api_key`` for server-side chat use.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import secrets
import sqlite3
import time
from pathlib import Path
from typing import Any

from restaurant_ai.auth import (
    LOCKOUT_SECONDS,
    MAX_FAILED_LOGINS,
    hash_password,
    validate_new_password,
    verify_password,
)
from restaurant_ai.keyvault import decrypt_secret, encrypt_secret, mask_secret
from restaurant_ai.security_log import hash_identifier, log_security_event
from restaurant_ai.storage import load_data, new_restaurant, slugify

BASE_DIR = Path(__file__).resolve().parent.parent
DEFAULT_DB_PATH = BASE_DIR / "data" / "restaurant_ai.db"
SESSION_DAYS = 7
SUPER_ADMIN = "super_admin"
OWNER = "owner"

SCHEMA = """
CREATE TABLE IF NOT EXISTS owners(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  email TEXT UNIQUE NOT NULL,
  password_hash TEXT NOT NULL,
  role TEXT NOT NULL DEFAULT 'owner',
  restaurant_id TEXT,
  failed_login_count INTEGER NOT NULL DEFAULT 0,
  locked_until REAL NOT NULL DEFAULT 0,
  created_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS restaurants(
  id TEXT PRIMARY KEY,
  owner_id INTEGER,
  profile_json TEXT NOT NULL,
  menu_json TEXT NOT NULL DEFAULT '[]',
  faqs_json TEXT NOT NULL DEFAULT '[]',
  domains_json TEXT NOT NULL DEFAULT '[]',
  widget_color TEXT NOT NULL DEFAULT '#1B5E20',
  enabled INTEGER NOT NULL DEFAULT 1,
  is_demo INTEGER NOT NULL DEFAULT 0,
  created_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS api_keys(
  restaurant_id TEXT PRIMARY KEY,
  provider TEXT NOT NULL,
  encrypted_key TEXT NOT NULL,
  masked TEXT NOT NULL,
  updated_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS sessions(
  token_hash TEXT PRIMARY KEY,
  owner_id INTEGER NOT NULL,
  expires_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS usage(
  restaurant_id TEXT NOT NULL,
  kind TEXT NOT NULL,
  count INTEGER NOT NULL DEFAULT 0,
  PRIMARY KEY(restaurant_id, kind)
);
"""


def db_path() -> Path:
    return Path(os.getenv("RESTAURANT_AI_DB") or DEFAULT_DB_PATH)


def connect(path: Path | None = None) -> sqlite3.Connection:
    target = Path(path) if path else db_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(target)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


def init_db(path: Path | None = None, *, migrate_demo: bool = True) -> None:
    with connect(path) as conn:
        conn.executescript(SCHEMA)
        if migrate_demo:
            _migrate_demo(conn)
        _bootstrap_super_admin(conn)


def _migrate_demo(conn: sqlite3.Connection) -> None:
    """Copy the JSON demo restaurant(s) into the DB once (idempotent)."""
    try:
        data = load_data()
    except Exception:
        return
    for restaurant in data.get("restaurants", []):
        conn.execute(
            "INSERT OR IGNORE INTO restaurants"
            "(id,owner_id,profile_json,menu_json,faqs_json,domains_json,enabled,is_demo,created_at)"
            " VALUES(?,NULL,?,?,?,'[]',1,1,?)",
            (
                restaurant["id"],
                json.dumps(restaurant.get("profile", {}), ensure_ascii=False),
                json.dumps(restaurant.get("menu", []), ensure_ascii=False),
                json.dumps(restaurant.get("faqs", []), ensure_ascii=False),
                time.time(),
            ),
        )


def _bootstrap_super_admin(conn: sqlite3.Connection) -> None:
    """Create Dhruv's super admin from env only; never via public signup.

    Set SUPER_ADMIN_EMAIL + SUPER_ADMIN_PASSWORD_HASH (a pbkdf2_sha256 hash
    from restaurant_ai.auth.hash_password) on the host. No plain password.
    """
    email = (os.getenv("SUPER_ADMIN_EMAIL") or "").strip().lower()
    password_hash = (os.getenv("SUPER_ADMIN_PASSWORD_HASH") or "").strip()
    if not email or not password_hash.startswith("pbkdf2_sha256$"):
        return
    conn.execute(
        "INSERT OR IGNORE INTO owners(email,password_hash,role,restaurant_id,created_at)"
        " VALUES(?,?,?,NULL,?)",
        (email, password_hash, SUPER_ADMIN, time.time()),
    )


# ---------------------------------------------------------------- restaurants

def _row_to_restaurant(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "id": row["id"],
        "profile": json.loads(row["profile_json"]),
        "menu": json.loads(row["menu_json"]),
        "faqs": json.loads(row["faqs_json"]),
        "domains": json.loads(row["domains_json"]),
        "widget_color": row["widget_color"],
        "enabled": bool(row["enabled"]),
        "is_demo": bool(row["is_demo"]),
        "owner_id": row["owner_id"],
        "created_at": row["created_at"],
    }


def get_db_restaurant(restaurant_id: str, path: Path | None = None) -> dict[str, Any] | None:
    init_db(path)
    with connect(path) as conn:
        row = conn.execute(
            "SELECT * FROM restaurants WHERE id=?", (restaurant_id,)
        ).fetchone()
    return _row_to_restaurant(row) if row else None


def save_restaurant(restaurant: dict[str, Any], path: Path | None = None) -> None:
    init_db(path)
    with connect(path) as conn:
        conn.execute(
            "UPDATE restaurants SET profile_json=?,menu_json=?,faqs_json=?,"
            "domains_json=?,widget_color=? WHERE id=?",
            (
                json.dumps(restaurant.get("profile", {}), ensure_ascii=False),
                json.dumps(restaurant.get("menu", []), ensure_ascii=False),
                json.dumps(restaurant.get("faqs", []), ensure_ascii=False),
                json.dumps(restaurant.get("domains", []), ensure_ascii=False),
                restaurant.get("widget_color") or "#1B5E20",
                restaurant["id"],
            ),
        )


def registered_origins(restaurant_id: str, path: Path | None = None) -> list[str]:
    restaurant = get_db_restaurant(restaurant_id, path)
    return list(restaurant["domains"]) if restaurant else []


def bump_usage(restaurant_id: str, kind: str, path: Path | None = None) -> None:
    try:
        init_db(path)
        with connect(path) as conn:
            conn.execute(
                "INSERT INTO usage(restaurant_id,kind,count) VALUES(?,?,1) "
                "ON CONFLICT(restaurant_id,kind) DO UPDATE SET count=count+1",
                (restaurant_id, kind),
            )
    except Exception:
        pass  # Usage counting must never break a customer request.


# ---------------------------------------------------------------------- auth

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def _owner_public(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "id": row["id"],
        "email": row["email"],
        "role": row["role"],
        "restaurant_id": row["restaurant_id"],
    }


def signup(email: str, password: str, restaurant_name: str,
           path: Path | None = None) -> dict[str, Any]:
    """Create an owner + their blank restaurant. Role is always 'owner'."""
    email = str(email or "").strip().lower()
    name = str(restaurant_name or "").strip()
    if not _EMAIL_RE.match(email) or len(email) > 254:
        raise ValueError("Please enter a valid email address.")
    if not (2 <= len(name) <= 100):
        raise ValueError("Please enter your restaurant/cafe name.")
    validate_new_password(password, email)
    init_db(path)
    with connect(path) as conn:
        if conn.execute("SELECT 1 FROM owners WHERE email=?", (email,)).fetchone():
            raise ValueError("This email is already registered. Please log in.")
        existing = {r[0] for r in conn.execute("SELECT id FROM restaurants")}
        base = slugify(name)
        restaurant_id, number = base, 2
        while restaurant_id in existing:
            restaurant_id, number = f"{base}-{number}", number + 1
        blank = new_restaurant({"restaurants": []}, name)
        cursor = conn.execute(
            "INSERT INTO owners(email,password_hash,role,restaurant_id,created_at)"
            " VALUES(?,?,?,?,?)",
            (email, hash_password(password), OWNER, restaurant_id, time.time()),
        )
        owner_id = cursor.lastrowid
        profile = blank["profile"]
        profile["email"] = email
        conn.execute(
            "INSERT INTO restaurants(id,owner_id,profile_json,menu_json,faqs_json,"
            "domains_json,enabled,is_demo,created_at) VALUES(?,?,?,'[]','[]','[]',1,0,?)",
            (restaurant_id, owner_id, json.dumps(profile, ensure_ascii=False), time.time()),
        )
    log_security_event("owner_signup", user=hash_identifier(email),
                       restaurant_id=restaurant_id)
    return {"email": email, "role": OWNER, "restaurant_id": restaurant_id}


def login(email: str, password: str, path: Path | None = None,
          now: float | None = None) -> dict[str, Any]:
    """Verify credentials (with lockout) and return a session token once."""
    email = str(email or "").strip().lower()
    now = time.time() if now is None else now
    init_db(path)
    with connect(path) as conn:
        row = conn.execute("SELECT * FROM owners WHERE email=?", (email,)).fetchone()
        if row is None:
            # Timing-safe-ish: still run one hash verification.
            verify_password(password or "", hash_password("dummy-password-12"))
            raise ValueError("Email or password is incorrect.")
        if float(row["locked_until"]) > now:
            raise ValueError("Too many wrong attempts. Please try again in 15 minutes.")
        if not verify_password(password or "", row["password_hash"]):
            failed = int(row["failed_login_count"]) + 1
            locked_until = now + LOCKOUT_SECONDS if failed >= MAX_FAILED_LOGINS else 0
            conn.execute(
                "UPDATE owners SET failed_login_count=?,locked_until=? WHERE id=?",
                (0 if locked_until else failed, locked_until, row["id"]),
            )
            conn.commit()  # persist failure count before raising (no rollback)
            if locked_until:
                log_security_event("auth_lockout", user=hash_identifier(email),
                                   lockout_seconds=LOCKOUT_SECONDS)
            raise ValueError("Email or password is incorrect.")
        conn.execute(
            "UPDATE owners SET failed_login_count=0,locked_until=0 WHERE id=?",
            (row["id"],),
        )
        token = secrets.token_urlsafe(32)
        conn.execute(
            "INSERT INTO sessions(token_hash,owner_id,expires_at) VALUES(?,?,?)",
            (hashlib.sha256(token.encode()).hexdigest(), row["id"],
             now + SESSION_DAYS * 86400),
        )
        owner = _owner_public(row)
    return {"token": token, **owner}


def owner_for_token(token: str, path: Path | None = None,
                    now: float | None = None) -> dict[str, Any] | None:
    if not token:
        return None
    now = time.time() if now is None else now
    init_db(path)
    with connect(path) as conn:
        row = conn.execute(
            "SELECT o.* FROM sessions s JOIN owners o ON o.id=s.owner_id "
            "WHERE s.token_hash=? AND s.expires_at>?",
            (hashlib.sha256(token.encode()).hexdigest(), now),
        ).fetchone()
    return _owner_public(row) if row else None


def logout(token: str, path: Path | None = None) -> None:
    if not token:
        return
    init_db(path)
    with connect(path) as conn:
        conn.execute(
            "DELETE FROM sessions WHERE token_hash=?",
            (hashlib.sha256(token.encode()).hexdigest(),),
        )


# ------------------------------------------------------------------ api keys

PROVIDERS = {"groq", "gemini"}


def set_api_key(restaurant_id: str, provider: str, api_key: str,
                path: Path | None = None) -> dict[str, Any]:
    provider = str(provider or "").strip().lower()
    api_key = str(api_key or "").strip()
    if provider not in PROVIDERS:
        raise ValueError("Choose Groq or Gemini.")
    if not (10 <= len(api_key) <= 300) or any(c.isspace() for c in api_key):
        raise ValueError("That API key does not look right. Please paste it again.")
    init_db(path)
    with connect(path) as conn:
        conn.execute(
            "INSERT INTO api_keys(restaurant_id,provider,encrypted_key,masked,updated_at)"
            " VALUES(?,?,?,?,?) ON CONFLICT(restaurant_id) DO UPDATE SET "
            "provider=excluded.provider,encrypted_key=excluded.encrypted_key,"
            "masked=excluded.masked,updated_at=excluded.updated_at",
            (restaurant_id, provider, encrypt_secret(api_key),
             mask_secret(api_key), time.time()),
        )
    log_security_event("api_key_saved", restaurant_id=restaurant_id, provider=provider)
    return api_key_status(restaurant_id, path)


def api_key_status(restaurant_id: str, path: Path | None = None) -> dict[str, Any]:
    init_db(path)
    with connect(path) as conn:
        row = conn.execute(
            "SELECT provider,masked,updated_at FROM api_keys WHERE restaurant_id=?",
            (restaurant_id,),
        ).fetchone()
    if not row:
        return {"configured": False, "provider": None, "masked": None}
    return {"configured": True, "provider": row["provider"], "masked": row["masked"]}


def delete_api_key(restaurant_id: str, path: Path | None = None) -> None:
    init_db(path)
    with connect(path) as conn:
        conn.execute("DELETE FROM api_keys WHERE restaurant_id=?", (restaurant_id,))


def decrypt_api_key(restaurant_id: str, path: Path | None = None) -> tuple[str, str] | None:
    """Server-side only: (provider, plain key) or None. Never expose via API."""
    try:
        init_db(path)
        with connect(path) as conn:
            row = conn.execute(
                "SELECT provider,encrypted_key FROM api_keys WHERE restaurant_id=?",
                (restaurant_id,),
            ).fetchone()
        if not row:
            return None
        return row["provider"], decrypt_secret(row["encrypted_key"])
    except Exception:
        return None


# ---------------------------------------------------------------- super admin

def list_restaurants_admin(path: Path | None = None) -> list[dict[str, Any]]:
    init_db(path)
    with connect(path) as conn:
        rows = conn.execute(
            "SELECT r.id,r.profile_json,r.enabled,r.is_demo,r.created_at,"
            "o.email AS owner_email FROM restaurants r "
            "LEFT JOIN owners o ON o.id=r.owner_id ORDER BY r.created_at"
        ).fetchall()
        usage = {
            (r["restaurant_id"], r["kind"]): r["count"]
            for r in conn.execute("SELECT * FROM usage")
        }
        key_rows = {
            r["restaurant_id"]: r["provider"]
            for r in conn.execute("SELECT restaurant_id,provider FROM api_keys")
        }
    result = []
    for row in rows:
        profile = json.loads(row["profile_json"])
        result.append({
            "id": row["id"],
            "name": profile.get("name", row["id"]),
            "owner_email": row["owner_email"],
            "enabled": bool(row["enabled"]),
            "is_demo": bool(row["is_demo"]),
            "created_at": row["created_at"],
            "api_key_provider": key_rows.get(row["id"]),
            "usage": {
                kind: usage.get((row["id"], kind), 0)
                for kind in ("chat", "order", "booking")
            },
        })
    return result


def set_restaurant_enabled(restaurant_id: str, enabled: bool,
                           path: Path | None = None) -> bool:
    init_db(path)
    with connect(path) as conn:
        cursor = conn.execute(
            "UPDATE restaurants SET enabled=? WHERE id=?",
            (1 if enabled else 0, restaurant_id),
        )
    return cursor.rowcount > 0
