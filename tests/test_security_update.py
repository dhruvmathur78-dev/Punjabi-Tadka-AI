import json
import pathlib
import time
import unittest

from restaurant_ai.api_security import (
    DEFAULT_ALLOWED_ORIGINS,
    docs_enabled,
    parse_allowed_origins,
    security_headers,
)
from restaurant_ai.auth import (
    SUPER_ADMIN,
    authenticate,
    authenticate_detailed,
    begin_totp_enrollment,
    change_password,
    confirm_totp_enrollment,
    create_user,
    disable_totp,
)
from restaurant_ai.security_log import log_security_event
from restaurant_ai.totp import generate_secret, totp_code, verify_totp

ROOT = pathlib.Path(__file__).resolve().parent.parent


class CorsAndDocsTest(unittest.TestCase):
    def test_default_origins_restricted_never_star(self):
        origins = parse_allowed_origins({})
        self.assertIn("https://dhruvmathur78-dev.github.io", origins)
        self.assertIn("http://localhost:8501", origins)
        self.assertNotIn("*", origins)
        self.assertEqual(origins, DEFAULT_ALLOWED_ORIGINS)

    def test_env_override_and_star_ignored(self):
        origins = parse_allowed_origins(
            {"ALLOWED_ORIGINS": "https://cafe.example/, * ,https://www.example.com"}
        )
        self.assertEqual(origins, ["https://cafe.example", "https://www.example.com"])
        # Star-only env falls back to the safe default, never to "*".
        self.assertEqual(parse_allowed_origins({"ALLOWED_ORIGINS": "*"}),
                         DEFAULT_ALLOWED_ORIGINS)

    def test_docs_off_unless_explicitly_enabled(self):
        self.assertFalse(docs_enabled({}))
        self.assertFalse(docs_enabled({"ENABLE_API_DOCS": "0"}))
        self.assertTrue(docs_enabled({"ENABLE_API_DOCS": "1"}))


class SecurityHeadersTest(unittest.TestCase):
    def test_api_headers_strict(self):
        headers = security_headers("/api/restaurants/punjabi-tadka/chat", is_https=True)
        self.assertIn("default-src 'none'", headers["Content-Security-Policy"])
        self.assertIn("frame-ancestors 'none'", headers["Content-Security-Policy"])
        self.assertEqual(headers["X-Frame-Options"], "DENY")
        self.assertEqual(headers["X-Content-Type-Options"], "nosniff")
        self.assertEqual(headers["Referrer-Policy"], "no-referrer")
        self.assertIn("camera=()", headers["Permissions-Policy"])
        self.assertIn("max-age=31536000", headers["Strict-Transport-Security"])

    def test_no_hsts_on_plain_http_local(self):
        headers = security_headers("/health", is_https=False, env={})
        self.assertNotIn("Strict-Transport-Security", headers)
        prod = security_headers("/health", is_https=False,
                                env={"ENVIRONMENT": "production"})
        self.assertIn("Strict-Transport-Security", prod)

    def test_demo_and_widget_headers(self):
        demo = security_headers("/demo", is_https=True)
        self.assertIn("script-src 'self'", demo["Content-Security-Policy"])
        self.assertIn("style-src 'self' 'unsafe-inline'", demo["Content-Security-Policy"])
        self.assertEqual(demo["X-Frame-Options"], "SAMEORIGIN")
        widget = security_headers("/widget.js", is_https=True)
        # Script must stay embeddable cross-site: no frame denial.
        self.assertNotIn("X-Frame-Options", widget)
        self.assertEqual(widget["Cross-Origin-Resource-Policy"], "cross-origin")

    def test_api_wiring_uses_helpers(self):
        source = (ROOT / "api.py").read_text(encoding="utf-8")
        self.assertIn("parse_allowed_origins()", source)
        self.assertIn('docs_url="/docs" if DOCS_ENABLED else None', source)
        self.assertIn("openapi_url", source)
        self.assertNotIn('os.getenv("ALLOWED_ORIGINS", "*")', source)


class PasswordPolicyAndLockoutTest(unittest.TestCase):
    def setUp(self):
        self.users = []
        create_user(self.users, "dhruv", "main-password-12", SUPER_ADMIN)

    def test_new_passwords_need_12_chars(self):
        with self.assertRaises(ValueError):
            create_user(self.users, "other", "short-pass", SUPER_ADMIN)
        with self.assertRaises(ValueError):
            change_password(self.users, "dhruv", "main-password-12", "short-pass")
        change_password(self.users, "dhruv", "main-password-12", "a longer passphrase")
        self.assertIsNotNone(authenticate(self.users, "dhruv", "a longer passphrase"))

    def test_existing_short_password_still_logs_in(self):
        # Simulate a pre-policy account by hashing directly.
        from restaurant_ai.auth import hash_password
        self.users.append({
            "username": "legacy", "password_hash": hash_password("old-short"),
            "role": SUPER_ADMIN, "restaurant_id": None, "session_version": 1,
        })
        self.assertIsNotNone(authenticate(self.users, "legacy", "old-short"))

    def test_lockout_after_5_failures_then_expires(self):
        now = 1_000_000.0
        for _ in range(4):
            user, reason = authenticate_detailed(
                self.users, "dhruv", "wrong-password", now=now)
            self.assertEqual(reason, "invalid")
        user, reason = authenticate_detailed(
            self.users, "dhruv", "wrong-password", now=now)
        self.assertEqual(reason, "locked")
        # Even the correct password is refused while locked.
        user, reason = authenticate_detailed(
            self.users, "dhruv", "main-password-12", now=now + 60)
        self.assertIsNone(user)
        self.assertEqual(reason, "locked")
        # After 15 minutes the correct password works and resets counters.
        user, reason = authenticate_detailed(
            self.users, "dhruv", "main-password-12", now=now + 901)
        self.assertEqual(reason, "ok")
        self.assertEqual(self.users[0]["failed_login_count"], 0)
        self.assertEqual(self.users[0]["locked_until"], 0)

    def test_success_resets_failure_count(self):
        now = time.time()
        for _ in range(3):
            authenticate_detailed(self.users, "dhruv", "wrong-password", now=now)
        authenticate_detailed(self.users, "dhruv", "main-password-12", now=now)
        self.assertEqual(self.users[0]["failed_login_count"], 0)


class TotpMfaTest(unittest.TestCase):
    def setUp(self):
        self.users = []
        create_user(self.users, "dhruv", "main-password-12", SUPER_ADMIN)
        self.now = 1_700_000_000.0

    def test_totp_rfc6238_vector(self):
        # RFC 6238 SHA1 test secret "12345678901234567890" (base32 below),
        # T=59 -> 94287082 (8 digits) -> 287082 (6 digits).
        secret = "GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ"
        self.assertEqual(totp_code(secret, at_time=59), "287082")
        self.assertTrue(verify_totp(secret, "287082", at_time=59))
        self.assertFalse(verify_totp(secret, "000000", at_time=59))

    def test_enroll_login_recovery_and_disable(self):
        secret, uri = begin_totp_enrollment(self.users, "dhruv")
        self.assertTrue(uri.startswith("otpauth://totp/"))
        # Not enabled until confirmed: password-only login still works.
        self.assertIsNotNone(authenticate(self.users, "dhruv", "main-password-12",
                                          now=self.now))
        with self.assertRaises(ValueError):
            confirm_totp_enrollment(self.users, "dhruv", "000000", now=self.now)
        codes = confirm_totp_enrollment(
            self.users, "dhruv", totp_code(secret, at_time=self.now), now=self.now)
        self.assertEqual(len(codes), 8)
        # Recovery codes stored hashed only.
        stored = json.dumps(self.users)
        for code in codes:
            self.assertNotIn(code, stored)
        # Password alone no longer enough.
        user, reason = authenticate_detailed(
            self.users, "dhruv", "main-password-12", now=self.now)
        self.assertEqual(reason, "mfa_required")
        # Authenticator code works.
        user, reason = authenticate_detailed(
            self.users, "dhruv", "main-password-12",
            totp_code(secret, at_time=self.now), now=self.now)
        self.assertEqual(reason, "ok")
        self.assertTrue(user["totp_enabled"])
        self.assertNotIn("totp_secret", user)
        # Recovery code works exactly once.
        user, reason = authenticate_detailed(
            self.users, "dhruv", "main-password-12", codes[0], now=self.now)
        self.assertEqual(reason, "ok")
        user, reason = authenticate_detailed(
            self.users, "dhruv", "main-password-12", codes[0], now=self.now)
        self.assertEqual(reason, "mfa_invalid")
        # Disable needs password + valid code.
        with self.assertRaises(ValueError):
            disable_totp(self.users, "dhruv", "main-password-12", "000000", now=self.now)
        disable_totp(self.users, "dhruv", "main-password-12",
                     totp_code(secret, at_time=self.now), now=self.now)
        self.assertIsNotNone(authenticate(self.users, "dhruv", "main-password-12",
                                          now=self.now))

    def test_generated_secret_roundtrip(self):
        secret = generate_secret()
        self.assertTrue(verify_totp(secret, totp_code(secret, at_time=self.now),
                                    at_time=self.now))


class SecurityLogAndConfigTest(unittest.TestCase):
    def test_log_drops_secret_and_pii_fields(self):
        with self.assertLogs("restaurant_ai.security", level="INFO") as logs:
            log_security_event("order_created", order_id="ORD-1",
                               phone="9999999999", api_key="sk-secret",
                               note="private")
        line = logs.output[0]
        self.assertIn('"event":"order_created"', line)
        self.assertIn("ORD-1", line)
        self.assertNotIn("9999999999", line)
        self.assertNotIn("sk-secret", line)
        self.assertNotIn("private", line)

    def test_dependencies_pinned_and_ci_present(self):
        for name in ("requirements.txt", "requirements-api.txt"):
            for line in (ROOT / name).read_text().splitlines():
                line = line.strip()
                if line and not line.startswith("#"):
                    self.assertIn("==", line, f"{name}: {line}")
        tests_yml = (ROOT / ".github/workflows/tests.yml").read_text()
        self.assertIn("pip-audit", tests_yml)
        self.assertIn("unittest", tests_yml)
        self.assertTrue((ROOT / ".github/workflows/codeql.yml").exists())
        dependabot = (ROOT / ".github/dependabot.yml").read_text()
        self.assertIn("package-ecosystem: pip", dependabot)
        self.assertIn("package-ecosystem: github-actions", dependabot)

    def test_env_example_has_no_star_default(self):
        env_example = (ROOT / ".env.example").read_text()
        self.assertNotIn("ALLOWED_ORIGINS=*", env_example)


if __name__ == "__main__":
    unittest.main()
