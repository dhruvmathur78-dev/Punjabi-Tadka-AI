"""Update 7: self-service onboarding, tenant isolation, own API keys."""

import os
import pathlib
import tempfile
import unittest
from unittest import mock

from restaurant_ai import db, owner_service
from restaurant_ai.auth import hash_password
from restaurant_ai.keyvault import decrypt_secret, encrypt_secret, mask_secret

ROOT = pathlib.Path(__file__).resolve().parent.parent
FAKE_KEY = "gsk_test_fake_key_1234567890abcd"


class Update7Test(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = pathlib.Path(self.tmp.name) / "test.db"
        db.init_db(self.path)
        db.signup("a@cafe.example", "owner-a-password", "Cafe A", self.path)
        db.signup("b@cafe.example", "owner-b-password", "Cafe B", self.path)
        self.a = db.login("a@cafe.example", "owner-a-password", self.path)
        self.b = db.login("b@cafe.example", "owner-b-password", self.path)

    def tearDown(self):
        self.tmp.cleanup()

    def test_signup_login_session_and_password_policy(self):
        self.assertEqual(self.a["role"], "owner")
        self.assertEqual(self.a["restaurant_id"], "cafe-a")
        owner = db.owner_for_token(self.a["token"], self.path)
        self.assertEqual(owner["email"], "a@cafe.example")
        db.logout(self.a["token"], self.path)
        self.assertIsNone(db.owner_for_token(self.a["token"], self.path))
        with self.assertRaises(ValueError):
            db.signup("c@cafe.example", "short", "Cafe C", self.path)
        with self.assertRaises(ValueError):  # duplicate email
            db.signup("a@cafe.example", "another-password-1", "Cafe A2", self.path)
        with self.assertRaises(ValueError):  # wrong password, generic message
            db.login("a@cafe.example", "wrong-password-1", self.path)

    def test_login_lockout(self):
        for _ in range(5):
            with self.assertRaises(ValueError):
                db.login("b@cafe.example", "wrong-password-1", self.path, now=1000.0)
        with self.assertRaises(ValueError):  # correct password still locked
            db.login("b@cafe.example", "owner-b-password", self.path, now=1060.0)
        ok = db.login("b@cafe.example", "owner-b-password", self.path,
                      now=1000.0 + 16 * 60)
        self.assertTrue(ok["token"])

    def test_tenant_isolation_crud(self):
        owner_service.update_profile(self.a, {
            "name": "Cafe A", "opening_time": "9:00 AM", "closing_time": "10:00 PM",
            "address": "Jaipur", "parking": True, "seating_capacity": 30,
        }, self.path)
        dish = owner_service.upsert_menu_item(self.a, {
            "name": "Masala Dosa", "category": "South Indian", "price": 149,
            "veg": True, "popular": True,
        }, self.path)
        owner_service.upsert_faq(self.a, {
            "question": "Parking?", "answer": "Yes", "keywords": "parking",
        }, self.path)
        view_a = owner_service.owner_view(self.a, self.path)
        view_b = owner_service.owner_view(self.b, self.path)
        self.assertEqual(view_a["profile"]["opening_time"], "9:00 AM")
        self.assertEqual(len(view_a["menu"]), 1)
        self.assertEqual(view_b["menu"], [])  # B cannot see A's menu
        self.assertNotEqual(view_b["profile"].get("address"), "Jaipur")
        with self.assertRaises(owner_service.OwnerError):  # B cannot delete A's dish
            owner_service.delete_menu_item(self.b, dish["id"], self.path)
        with self.assertRaises(owner_service.OwnerError):  # owner is not super admin
            owner_service.admin_list(self.a, self.path)
        self.assertIn('data-restaurant-id="cafe-a"', view_a["embed_code"])

    def test_domains_normalised_and_registered(self):
        domains = owner_service.update_domains(
            self.a, ["Example.com", "https://www.example.com/menu", "example.com"],
            self.path)
        self.assertEqual(domains, ["https://example.com", "https://www.example.com"])
        self.assertEqual(db.registered_origins("cafe-a", self.path), domains)
        self.assertEqual(db.registered_origins("cafe-b", self.path), [])
        for bad in ("*.example.com", "not a domain", "https://"):
            with self.assertRaises(owner_service.OwnerError):
                owner_service.normalize_domain(bad)

    def test_api_key_encrypted_masked_and_testable(self):
        status = owner_service.save_own_api_key(self.a, "groq", FAKE_KEY, self.path)
        self.assertTrue(status["configured"])
        self.assertEqual(status["masked"], mask_secret(FAKE_KEY))
        self.assertNotIn(FAKE_KEY, str(status))
        raw = self.path.read_bytes()
        self.assertNotIn(FAKE_KEY.encode(), raw)  # never stored plain
        provider, plain = db.decrypt_api_key("cafe-a", self.path)
        self.assertEqual((provider, plain), ("groq", FAKE_KEY))
        # Mock provider: test-key endpoint logic without network.
        class FakeResponse:
            def __enter__(self): return self
            def __exit__(self, *args): return False
            def read(self, _n=-1):
                return b'{"choices":[{"message":{"content":"OK"}}]}'
        result = owner_service.test_own_api_key(
            self.a, self.path, opener=lambda req, timeout=0: FakeResponse())
        self.assertTrue(result["ok"])
        owner_service.remove_own_api_key(self.a, self.path)
        self.assertFalse(db.api_key_status("cafe-a", self.path)["configured"])

    def test_keyvault_tamper_detected(self):
        stored = encrypt_secret(FAKE_KEY)
        self.assertNotIn(FAKE_KEY, stored)
        self.assertEqual(decrypt_secret(stored), FAKE_KEY)
        tampered = stored[:-4] + ("AAAA" if not stored.endswith("AAAA") else "BBBB")
        with self.assertRaises(Exception):
            decrypt_secret(tampered)

    def test_own_key_first_env_only_for_demo(self):
        from restaurant_ai import api_service
        with mock.patch.dict(os.environ, {
            "RESTAURANT_AI_DB": str(self.path),
            "GROQ_API_KEY": "env-key-for-demo-only-1234",
        }):
            # Tenant without own key: no key at all (never Dhruv's env key).
            tenant = db.get_db_restaurant("cafe-a", self.path)
            config = api_service._llm_config_for(tenant)
            self.assertEqual(config.groq_api_key, "")
            # Tenant with own key: own key wins.
            owner_service.save_own_api_key(self.a, "groq", FAKE_KEY, self.path)
            config = api_service._llm_config_for(tenant)
            self.assertEqual(config.groq_api_key, FAKE_KEY)
            # Demo keeps env fallback.
            demo = db.get_db_restaurant("punjabi-tadka", self.path)
            self.assertTrue(demo["is_demo"])
            config = api_service._llm_config_for(demo)
            self.assertEqual(config.groq_api_key, "env-key-for-demo-only-1234")

    def test_super_admin_disable_and_demo_public(self):
        with db.connect(self.path) as conn:
            conn.execute(
                "INSERT INTO owners(email,password_hash,role,restaurant_id,created_at)"
                " VALUES(?,?,?,?,?)",
                ("dhruv@example.com", hash_password("super-admin-pass-1"),
                 db.SUPER_ADMIN, None, 0),
            )
        admin = db.login("dhruv@example.com", "super-admin-pass-1", self.path)
        rows = owner_service.admin_list(admin, self.path)
        ids = {row["id"] for row in rows}
        self.assertTrue({"punjabi-tadka", "cafe-a", "cafe-b"} <= ids)
        self.assertNotIn(FAKE_KEY, str(rows))
        with self.assertRaises(owner_service.OwnerError):  # super has no owner panel
            owner_service.owner_view(admin, self.path)
        owner_service.admin_set_enabled(admin, "cafe-a", False, self.path)
        from restaurant_ai.api_service import ApiError, public_restaurant
        with mock.patch.dict(os.environ, {"RESTAURANT_AI_DB": str(self.path)}):
            with self.assertRaises(ApiError) as ctx:
                public_restaurant("cafe-a")
            self.assertEqual(ctx.exception.status_code, 403)
            demo = public_restaurant("punjabi-tadka")
            self.assertEqual(demo["profile"]["name"], "Punjabi Tadka")
            self.assertEqual(len(demo["menu"]), 141)

    def test_api_wiring_and_panel_present(self):
        api = (ROOT / "api.py").read_text(encoding="utf-8")
        for needle in ("/api/auth/signup", "/api/owner/restaurant",
                       "/api/owner/api-key/test", "/api/admin/restaurants",
                       '"/owner"', "registered_origins", "parse_allowed_origins()"):
            self.assertIn(needle, api)
        panel = (ROOT / "examples" / "owner-panel.html").read_text(encoding="utf-8")
        for needle in ("Signup", "API key", "embed", "Main Admin"):
            self.assertIn(needle, panel)


if __name__ == "__main__":
    unittest.main()
