import copy
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path

from restaurant_ai.api_service import (
    ApiError,
    chat,
    create_booking_request,
    create_order_request,
    public_restaurant,
)
from restaurant_ai.storage import DEFAULT_DATA

ROOT = Path(__file__).resolve().parent.parent


class Update4Test(unittest.TestCase):
    def setUp(self):
        self.data = copy.deepcopy(DEFAULT_DATA)

    def test_public_restaurant_has_variants_no_admin_data(self):
        public = public_restaurant("punjabi-tadka", self.data)
        self.assertEqual(public["profile"]["name"], "Punjabi Tadka")
        paneer = next(
            item for item in public["menu"] if item["name"] == "Paneer Butter Masala"
        )
        self.assertEqual(
            paneer["variants"],
            [{"name": "Half", "price": 149.0}, {"name": "Full", "price": 279.0}],
        )
        self.assertNotIn("users", public)
        self.assertNotIn("password", str(public).lower())

    def test_unknown_restaurant_404(self):
        with self.assertRaises(ApiError) as caught:
            public_restaurant("not-a-restaurant", self.data)
        self.assertEqual(caught.exception.status_code, 404)

    def test_api_chat_local_answer(self):
        result = chat(
            "punjabi-tadka", "Restaurant kab band hota hai?", data=self.data
        )
        self.assertIn("11:00 PM", result["answer"])

    def test_order_price_recalculated_on_server(self):
        with tempfile.TemporaryDirectory() as folder:
            result = create_order_request(
                "punjabi-tadka",
                {
                    "name": "Test",
                    "phone": "9999999999",
                    "order_type": "Pickup",
                    # A browser trying to send a fake price must be ignored.
                    "price": 1,
                },
                [
                    {
                        "name": "Paneer Butter Masala",
                        "variant": "Full",
                        "quantity": 2,
                        "price": 1,
                    },
                    {"name": "Chur Chur Naan", "variant": "Regular", "quantity": 1},
                ],
                data=self.data,
                orders_path=Path(folder) / "orders.json",
            )
            self.assertEqual(result["total"], 2 * 279 + 99)
            self.assertTrue(result["order_id"].startswith("ORD-"))

    def test_order_rejects_unknown_and_mrp_dish(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "orders.json"
            customer = {"name": "Test", "phone": "9999999999"}
            with self.assertRaises(ApiError):
                create_order_request(
                    "punjabi-tadka", customer,
                    [{"name": "Invented Dish", "quantity": 1}],
                    data=self.data, orders_path=path,
                )
            with self.assertRaises(ApiError):
                create_order_request(
                    "punjabi-tadka", customer,
                    [{"name": "Mineral Water", "quantity": 1}],
                    data=self.data, orders_path=path,
                )

    def test_booking_request_validation(self):
        tomorrow = (date.today() + timedelta(days=1)).isoformat()
        with tempfile.TemporaryDirectory() as folder:
            result = create_booking_request(
                "punjabi-tadka",
                {"name": "Test", "phone": "9999999999"},
                tomorrow,
                "19:00",
                4,
                data=self.data,
                bookings_path=Path(folder) / "bookings.json",
            )
            self.assertTrue(result["booking_id"].startswith("TBL-"))
            with self.assertRaises(ApiError):
                create_booking_request(
                    "punjabi-tadka",
                    {"name": "Test", "phone": "9999999999"},
                    tomorrow,
                    "09:00",
                    4,
                    data=self.data,
                    bookings_path=Path(folder) / "bookings.json",
                )

    def test_widget_and_demo_embed_contract(self):
        widget = (ROOT / "widget" / "restaurant-ai-widget.js").read_text()
        demo = (ROOT / "examples" / "embed-demo.html").read_text()
        self.assertIn("data-restaurant-id", widget)
        self.assertIn("/api/restaurants/", widget)
        self.assertIn("Book Table", widget)
        self.assertIn('data-restaurant-id="punjabi-tadka"', demo)
        self.assertNotIn("GROQ_API_KEY", widget)
        self.assertNotIn("GEMINI_API_KEY", widget)


if __name__ == "__main__":
    unittest.main()
