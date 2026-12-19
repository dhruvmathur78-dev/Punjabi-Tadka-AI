import copy
import tempfile
import unittest
from datetime import date, time
from pathlib import Path

from restaurant_ai.orders import (
    add_to_cart,
    cart_count,
    cart_items,
    cart_total,
    dish_variants,
    parse_add_request,
    set_cart_quantity,
    validate_booking,
)
from restaurant_ai.records import (
    create_booking,
    create_order,
    list_bookings,
    list_orders,
    update_status,
)
from restaurant_ai.storage import DEFAULT_DATA


class Update3Test(unittest.TestCase):
    def setUp(self):
        self.restaurant = copy.deepcopy(DEFAULT_DATA["restaurants"][0])
        self.menu = self.restaurant["menu"]
        self.by_name = {item["name"]: item for item in self.menu}

    def test_cart_half_full_and_total(self):
        cart = {}
        add_to_cart(cart, self.by_name["Chur Chur Naan"], "Regular", 2)
        add_to_cart(cart, self.by_name["Paneer Butter Masala"], "Full", 1)
        add_to_cart(cart, self.by_name["Paneer Butter Masala"], "Half", 1)
        self.assertEqual(cart_count(cart), 4)
        self.assertEqual(cart_total(cart), 2 * 99 + 279 + 149)
        key = cart_items(cart)[0]["key"]
        set_cart_quantity(cart, key, 0)
        self.assertEqual(cart_count(cart), 2)

    def test_mrp_item_cannot_be_added(self):
        self.assertEqual(dish_variants(self.by_name["Mineral Water"]), [])
        with self.assertRaises(ValueError):
            add_to_cart({}, self.by_name["Mineral Water"])

    def test_chat_add_request(self):
        parsed = parse_add_request("Add 2 Chur Chur Naan to cart", self.menu)
        self.assertIsNotNone(parsed)
        item, variant, quantity = parsed
        self.assertEqual(item["name"], "Chur Chur Naan")
        self.assertEqual(quantity, 2)
        parsed = parse_add_request(
            "Add full Paneer Butter Masala to cart", self.menu
        )
        self.assertEqual(parsed[1], "Full")
        self.assertIsNone(parse_add_request("Show me the menu", self.menu))

    def test_order_record_private_file_flow(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "orders.json"
            cart = {}
            add_to_cart(cart, self.by_name["Special Thali"], "Regular", 1)
            order = create_order(
                "punjabi-tadka",
                "Punjabi Tadka",
                {"name": "Test", "phone": "999", "order_type": "Pickup"},
                cart_items(cart),
                cart_total(cart),
                path=path,
            )
            self.assertTrue(order["id"].startswith("ORD-"))
            self.assertEqual(list_orders("punjabi-tadka", path)[0]["total"], 229)
            self.assertEqual(list_orders("other-restaurant", path), [])
            update_status(order["id"], "Confirmed", path)
            self.assertEqual(list_orders("punjabi-tadka", path)[0]["status"], "Confirmed")

    def test_booking_validation_and_record(self):
        profile = self.restaurant["profile"]
        self.assertEqual(
            validate_booking(profile, date(2026, 12, 20), time(19, 0), 4,
                             today=date(2026, 12, 19)),
            [],
        )
        errors = validate_booking(
            profile, date(2026, 12, 18), time(9, 0), 50,
            today=date(2026, 12, 19),
        )
        self.assertGreaterEqual(len(errors), 3)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "bookings.json"
            booking = create_booking(
                "punjabi-tadka", "Punjabi Tadka",
                {"name": "Test", "phone": "999"},
                "2026-12-20", "07:00 PM", 4, path=path,
            )
            self.assertTrue(booking["id"].startswith("TBL-"))
            self.assertEqual(len(list_bookings("punjabi-tadka", path)), 1)
            self.assertEqual(list_bookings("other", path), [])


if __name__ == "__main__":
    unittest.main()
