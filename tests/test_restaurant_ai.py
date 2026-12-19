import copy
import json
import tempfile
import unittest
from pathlib import Path

from restaurant_ai.chat_engine import answer_question
from restaurant_ai.storage import DEFAULT_DATA, load_data, new_restaurant, save_data


class RestaurantAITest(unittest.TestCase):
    def setUp(self):
        self.data = copy.deepcopy(DEFAULT_DATA)
        self.restaurant = self.data["restaurants"][0]

    def test_demo_is_punjabi_tadka(self):
        self.assertEqual(self.restaurant["id"], "punjabi-tadka")
        self.assertEqual(self.restaurant["profile"]["name"], "Punjabi Tadka")

    def test_answers_use_admin_data(self):
        self.assertIn("11:00 AM", answer_question(self.restaurant, "What are your timings?"))
        self.assertIn("Raja Park", answer_question(self.restaurant, "Where are you located?"))
        self.assertIn("Parking is available", answer_question(self.restaurant, "Is parking available?"))
        self.assertIn("Paneer Tikka", answer_question(self.restaurant, "Which dish is most popular?"))
        self.assertIn("₹219", answer_question(self.restaurant, "What is the price of Paneer Tikka?"))

    def test_price_and_veg_filter(self):
        answer = answer_question(self.restaurant, "Show veg dishes under 150")
        self.assertIn("Chur Chur Naan", answer)
        self.assertIn("Aloo Kulcha", answer)
        self.assertNotIn("**Paneer Tikka**", answer)

    def test_unknown_question_does_not_invent(self):
        answer = answer_question(self.restaurant, "Do you have a swimming pool?")
        self.assertIn("don't have that information", answer)

    def test_admin_change_changes_answer(self):
        self.restaurant["profile"]["closing_time"] = "10:30 PM"
        self.assertIn("10:30 PM", answer_question(self.restaurant, "When do you close?"))

    def test_new_restaurant_gets_unique_id(self):
        cafe = new_restaurant(self.data, "My Cafe")
        self.assertEqual(cafe["id"], "my-cafe")
        self.data["restaurants"].append(cafe)
        second = new_restaurant(self.data, "My Cafe")
        self.assertEqual(second["id"], "my-cafe-2")

    def test_save_and_load_round_trip(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "restaurants.json"
            save_data(self.data, path)
            loaded = load_data(path)
            self.assertEqual(loaded, self.data)
            # The saved file is valid JSON an admin/developer can inspect.
            self.assertEqual(json.loads(path.read_text(encoding="utf-8")), self.data)


if __name__ == "__main__":
    unittest.main()
