import copy
import tempfile
import unittest
from pathlib import Path

from restaurant_ai.api_service import ApiError, create_booking_request, create_order_request, public_restaurant
from restaurant_ai.chat_engine import answer_question
from restaurant_ai.orders import add_to_cart, cart_items
from restaurant_ai.storage import DEFAULT_DATA


class Round2Test(unittest.TestCase):
    def setUp(self):
        self.data = copy.deepcopy(DEFAULT_DATA)
        self.restaurant = self.data["restaurants"][0]

    def test_chat_wrong_topic_hijacks_fixed(self):
        self.assertIn("not been added", answer_question(self.restaurant, "card payment"))
        self.assertIn("live order status", answer_question(self.restaurant, "mera order kahan hai"))
        self.assertIn("Sorry you had a problem", answer_question(self.restaurant, "khana kharab tha"))
        self.assertIn("Book Table tab", answer_question(self.restaurant, "table book karna hai"))
        self.assertIn("add nahi ki", answer_question(self.restaurant, "delivery charge kitna"))
        self.assertIn("add nahi ki", answer_question(self.restaurant, "discount hai kya"))

    def test_chat_typos_ambiguity_and_hinglish_price(self):
        self.assertIn("Chur Chur Naan", answer_question(self.restaurant, "chur chur nan price"))
        self.assertIn("Paneer Butter Masala", answer_question(self.restaurant, "paneer price"))
        self.assertIn("under ₹200", answer_question(self.restaurant, "200 se kam paneer"))
        self.assertIn("Paneer Butter Masala", answer_question(self.restaurant, "पनीर का दाम"))
        self.assertIn("more than one category", answer_question(self.restaurant, "Soya Chap Masala price"))

    def test_no_dummy_phone_published(self):
        self.assertEqual(self.restaurant["profile"]["phone"], "")
        self.assertIn("not added yet", answer_question(self.restaurant, "phone number"))

    def test_duplicate_dish_category_order_pricing(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = create_order_request(
                "punjabi-tadka",
                {"name": "Test", "phone": "9876543210", "order_type": "Pickup"},
                [{"name": "Soya Chap Masala", "category": "Vegetable Special", "variant": "Half", "quantity": 2}],
                data=self.data,
                orders_path=Path(tmp) / "orders.json",
            )
        self.assertEqual(result["total"], 278)
        self.assertEqual(result["items"][0]["category"], "Vegetable Special")

    def test_duplicate_dish_ambiguous_order_rejected(self):
        for item in self.restaurant["menu"]:
            if item["name"] == "Soya Chap Masala" and item["category"] == "Vegetable Special":
                item["price_half"] = item["price_full"] = 0
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ApiError):
                create_order_request(
                    "punjabi-tadka",
                    {"name": "Test", "phone": "9876543210", "order_type": "Pickup"},
                    [{"name": "Soya Chap Masala", "variant": "Regular", "quantity": 1}],
                    data=self.data,
                    orders_path=Path(tmp) / "orders.json",
                )

    def test_cart_keys_include_category(self):
        menu = self.restaurant["menu"]
        starter = next(i for i in menu if i["name"] == "Soya Chap Masala" and i["category"] == "Starters")
        veg = next(i for i in menu if i["name"] == "Soya Chap Masala" and i["category"] == "Vegetable Special")
        cart = {}
        add_to_cart(cart, starter, "Regular", 1)
        add_to_cart(cart, veg, "Half", 1)
        self.assertEqual(len(cart_items(cart)), 2)

    def test_order_idempotency_key_prevents_duplicate(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "orders.json"
            customer = {"name": "Test", "phone": "9876543210", "order_type": "Pickup", "idempotency_key": "retry-1"}
            items = [{"name": "Chur Chur Naan", "variant": "Regular", "quantity": 1}]
            first = create_order_request("punjabi-tadka", customer, items, data=self.data, orders_path=path)
            second = create_order_request("punjabi-tadka", customer, items, data=self.data, orders_path=path)
            self.assertEqual(first["order_id"], second["order_id"])

    def test_idempotency_mismatch_and_flags(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "orders.json"
            customer = {"name": "Test", "phone": "9876543210", "order_type": "Pickup", "idempotency_key": "same"}
            create_order_request("punjabi-tadka", customer, [{"name": "Chur Chur Naan", "variant": "Regular", "quantity": 1}], data=self.data, orders_path=path)
            with self.assertRaises(ApiError):
                create_order_request("punjabi-tadka", customer, [{"name": "Chur Chur Naan", "variant": "Regular", "quantity": 2}], data=self.data, orders_path=path)
        self.restaurant["profile"]["home_delivery"] = False
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ApiError):
                create_order_request("punjabi-tadka", {"name": "Test", "phone": "9876543210", "order_type": "Home delivery", "address": "Jaipur"}, [{"name": "Chur Chur Naan", "variant": "Regular", "quantity": 1}], data=self.data, orders_path=Path(tmp) / "o.json")

    def test_public_menu_bad_rows_skipped(self):
        self.restaurant["menu"] = ["bad", {"name": "Hidden", "available": "false", "price": 10}, {"name": "Bool", "available": True, "price": True}]
        menu = public_restaurant("punjabi-tadka", self.data)["menu"]
        self.assertEqual([item["name"] for item in menu], ["Bool"])
        self.assertEqual(menu[0]["variants"], [])

    def test_widget_a11y_and_category_contract(self):
        widget = Path("widget/restaurant-ai-widget.js").read_text(encoding="utf-8")
        for text in ["aria-expanded", "aria-live", "Escape", "category: item.category", "100dvh"]:
            self.assertIn(text, widget)


if __name__ == "__main__":
    unittest.main()
