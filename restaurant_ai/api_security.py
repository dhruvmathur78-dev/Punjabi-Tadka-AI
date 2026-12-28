"""Pure helpers for API CORS + security headers (unit-testable, no FastAPI).

CORS policy: the widget is embedded on restaurant websites, so the API must
allow those origins — but never ``*`` by default. The default allow-list is
Dhruv's live website plus local development origins. Every additional
restaurant website must be added explicitly through ``ALLOWED_ORIGINS``
(comma-separated) on the host; a ``*`` entry is ignored with a warning.
"""

from __future__ import annotations

import logging
import os
from typing import Mapping

logger = logging.getLogger(__name__)

DEFAULT_ALLOWED_ORIGINS = [
    "https://dhruvmathur78-dev.github.io",
    "http://localhost:8000",
    "http://127.0.0.1:8000",
    "http://localhost:8501",
    "http://127.0.0.1:8501",
    "http://localhost:3000",
    "http://127.0.0.1:3000",
    "http://localhost:5173",
    "http://127.0.0.1:5173",
]

_PERMISSIONS_POLICY = (
    "camera=(), microphone=(), geolocation=(), payment=(), usb=(), "
    "accelerometer=(), gyroscope=(), magnetometer=()"
)


def parse_allowed_origins(env: Mapping[str, str] | None = None) -> list[str]:
    env = os.environ if env is None else env
    raw = (env.get("ALLOWED_ORIGINS") or "").strip()
    if not raw:
        return list(DEFAULT_ALLOWED_ORIGINS)
    origins: list[str] = []
    for part in raw.split(","):
        origin = part.strip().rstrip("/")
        if not origin:
            continue
        if origin == "*":
            logger.warning(
                "ALLOWED_ORIGINS contains '*': ignored. List each restaurant "
                "website origin explicitly instead."
            )
            continue
        if origin not in origins:
            origins.append(origin)
    return origins or list(DEFAULT_ALLOWED_ORIGINS)


def docs_enabled(env: Mapping[str, str] | None = None) -> bool:
    """API docs (/docs, /redoc, /openapi.json) are local-dev only."""
    env = os.environ if env is None else env
    return (env.get("ENABLE_API_DOCS") or "").strip().lower() in {"1", "true", "yes"}


def security_headers(
    path: str,
    *,
    is_https: bool = False,
    env: Mapping[str, str] | None = None,
) -> dict[str, str]:
    """Headers for one response, tuned by surface:

    - API JSON: strictest CSP, cannot be framed.
    - /demo HTML: same-origin page; inline <style> and the widget's injected
      inline styles need style-src 'unsafe-inline'; widget script is 'self'.
    - /widget.js: a script other sites embed — no frame restriction (it is
      loaded as a script, not framed), strict CSP for direct navigation.
    HSTS only on HTTPS (or ENVIRONMENT=production behind a TLS proxy).
    """
    env = os.environ if env is None else env
    headers = {
        "X-Content-Type-Options": "nosniff",
        "Referrer-Policy": "no-referrer",
        "Permissions-Policy": _PERMISSIONS_POLICY,
        "Cross-Origin-Opener-Policy": "same-origin",
    }
    if path == "/widget.js":
        headers["Content-Security-Policy"] = (
            "default-src 'none'; base-uri 'none'; form-action 'none'"
        )
        headers["Cross-Origin-Resource-Policy"] = "cross-origin"
    elif path in {"/demo", "/owner", "/signup", "/admin"}:
        headers["Content-Security-Policy"] = (
            "default-src 'self'; script-src 'self' 'unsafe-inline'; "
            "style-src 'self' 'unsafe-inline'; img-src 'self' data: https:; "
            "connect-src 'self'; font-src 'self' data:; object-src 'none'; "
            "base-uri 'self'; form-action 'self'; frame-ancestors 'self'"
        )
        headers["X-Frame-Options"] = "SAMEORIGIN"
    else:
        headers["Content-Security-Policy"] = (
            "default-src 'none'; frame-ancestors 'none'; "
            "base-uri 'none'; form-action 'none'"
        )
        headers["X-Frame-Options"] = "DENY"
    production = (env.get("ENVIRONMENT") or "").strip().lower() == "production"
    if is_https or production:
        headers["Strict-Transport-Security"] = (
            "max-age=31536000; includeSubDomains"
        )
    return headers
