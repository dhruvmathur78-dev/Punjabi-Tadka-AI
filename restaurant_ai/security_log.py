"""Structured security-event logging (JSON lines, no secrets/PII).

Events go to the ``restaurant_ai.security`` logger as one JSON object per
line so a host log viewer / future log service can parse them. Callers must
pass only safe fields (event names, record IDs, counts, hashed usernames).
As a safety net, keys that look like secrets or personal data are dropped
and long values are truncated.
"""

from __future__ import annotations

import hashlib
import json
import logging
import time
from typing import Any

logger = logging.getLogger("restaurant_ai.security")

_BLOCKED_KEY_PARTS = (
    "password", "secret", "token", "api_key", "apikey", "authorization",
    "cookie", "phone", "email", "address", "note", "question", "message",
    "totp", "recovery", "otp", "code",
)
_MAX_VALUE = 200


def hash_identifier(value: str) -> str:
    """Short stable hash so logs can correlate a user without naming them."""
    return hashlib.sha256(value.strip().lower().encode("utf-8")).hexdigest()[:12]


def _safe(fields: dict[str, Any]) -> dict[str, Any]:
    clean: dict[str, Any] = {}
    for key, value in fields.items():
        lowered = str(key).lower()
        if any(part in lowered for part in _BLOCKED_KEY_PARTS):
            continue
        if isinstance(value, str) and len(value) > _MAX_VALUE:
            value = value[:_MAX_VALUE] + "…"
        if isinstance(value, (str, int, float, bool)) or value is None:
            clean[str(key)] = value
        else:
            clean[str(key)] = str(value)[:_MAX_VALUE]
    return clean


def log_security_event(event: str, **fields: Any) -> None:
    payload = {"ts": int(time.time()), "event": event, **_safe(fields)}
    logger.info(json.dumps(payload, ensure_ascii=False, separators=(",", ":")))
