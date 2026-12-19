import unittest

from restaurant_ai.auth import (
    RESTAURANT_ADMIN,
    SUPER_ADMIN,
    authenticate,
    can_manage_restaurant,
    change_password,
    create_user,
)


class AuthTest(unittest.TestCase):
    def setUp(self):
        self.users = []
        create_user(self.users, "dhruv", "main-password", SUPER_ADMIN)
        create_user(
            self.users,
            "punjabi-admin",
            "punjabi-password",
            RESTAURANT_ADMIN,
            restaurant_id="punjabi-tadka",
        )
        create_user(
            self.users,
            "cafe-admin",
            "cafe-password",
            RESTAURANT_ADMIN,
            restaurant_id="my-cafe",
        )

    def test_password_is_hashed_not_plain_text(self):
        stored = self.users[1]["password_hash"]
        self.assertNotIn("punjabi-password", stored)
        self.assertTrue(stored.startswith("pbkdf2_sha256$"))

    def test_each_restaurant_admin_logs_in_separately(self):
        punjabi = authenticate(self.users, "punjabi-admin", "punjabi-password")
        cafe = authenticate(self.users, "cafe-admin", "cafe-password")
        self.assertEqual(punjabi["restaurant_id"], "punjabi-tadka")
        self.assertEqual(cafe["restaurant_id"], "my-cafe")
        self.assertNotIn("password_hash", punjabi)

    def test_restaurant_admin_can_manage_only_own_restaurant(self):
        punjabi = authenticate(self.users, "punjabi-admin", "punjabi-password")
        self.assertTrue(can_manage_restaurant(punjabi, "punjabi-tadka"))
        self.assertFalse(can_manage_restaurant(punjabi, "my-cafe"))

    def test_super_admin_can_manage_all_restaurants(self):
        main = authenticate(self.users, "dhruv", "main-password")
        self.assertTrue(can_manage_restaurant(main, "punjabi-tadka"))
        self.assertTrue(can_manage_restaurant(main, "my-cafe"))

    def test_wrong_password_and_duplicate_username_are_rejected(self):
        self.assertIsNone(authenticate(self.users, "punjabi-admin", "wrong-password"))
        with self.assertRaises(ValueError):
            create_user(
                self.users,
                "punjabi-admin",
                "another-password",
                RESTAURANT_ADMIN,
                restaurant_id="another-cafe",
            )

    def test_change_password(self):
        change_password(
            self.users, "cafe-admin", "cafe-password", "new-cafe-password"
        )
        self.assertIsNone(authenticate(self.users, "cafe-admin", "cafe-password"))
        self.assertIsNotNone(
            authenticate(self.users, "cafe-admin", "new-cafe-password")
        )


if __name__ == "__main__":
    unittest.main()
