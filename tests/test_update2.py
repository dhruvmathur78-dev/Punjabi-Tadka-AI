import copy
import io
import json
import unittest

from restaurant_ai.chat_engine import answer_question
from restaurant_ai.llm import LLMConfig, ask_llm, build_system_prompt
from restaurant_ai.storage import DEFAULT_DATA


class FakeResponse(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()


class Update2Test(unittest.TestCase):
    def setUp(self):
        self.restaurant = copy.deepcopy(DEFAULT_DATA["restaurants"][0])

    def test_full_demo_menu_from_photos(self):
        self.assertEqual(len(self.restaurant["menu"]), 141)
        answer = answer_question(self.restaurant, "What is the price of Paneer Butter Masala?")
        self.assertIn("Half ₹149 / Full ₹279", answer)
        self.assertIn("₹99", answer_question(self.restaurant, "Chur Chur Naan price"))
        self.assertIn(
            "₹140",
            answer_question(self.restaurant, "Punjabi Special Amritsari Kulcha price"),
        )

    def test_full_menu_shows_categories_not_141_lines(self):
        answer = answer_question(self.restaurant, "Show me the menu")
        self.assertIn("141 items", answer)
        self.assertIn("Kulcha", answer)
        self.assertLess(len(answer.splitlines()), 40)

    def test_hinglish_and_hindi(self):
        self.assertIn("sabse popular", answer_question(self.restaurant, "Sabse accha dish kya hai?"))
        self.assertIn("band hota hai", answer_question(self.restaurant, "Restaurant kab band hota hai?"))
        self.assertIn("का मेनू", answer_question(self.restaurant, "मेनू दिखाओ"))

    def test_filters_and_recommendation(self):
        kulcha = answer_question(self.restaurant, "Kulcha menu dikhao")
        self.assertIn("Aloo Kulcha", kulcha)
        under = answer_question(self.restaurant, "Veg dishes under 100")
        self.assertIn("Chur Chur Naan", under)
        self.assertNotIn("Paneer Tikka", under)
        family = answer_question(
            self.restaurant, "Family dinner ke liye kya recommend karoge?"
        )
        self.assertIn("recommendation", family)
        self.assertIn("Thali", family)

    def test_spicy_filter(self):
        answer = answer_question(self.restaurant, "Show spicy dishes")
        self.assertIn("Chilly Paneer", answer)

    def test_llm_prompt_is_grounded(self):
        prompt = build_system_prompt(self.restaurant)
        self.assertIn("Answer ONLY using the restaurant data", prompt)
        self.assertIn("Never invent", prompt)
        self.assertIn("Paneer Butter Masala", prompt)

    def test_groq_is_called_only_for_unknown_question(self):
        calls = []

        def fake_opener(request, timeout=0):
            calls.append(request.full_url)
            payload = {
                "choices": [
                    {"message": {"content": "Please contact the restaurant for that."}}
                ]
            }
            return FakeResponse(json.dumps(payload).encode())

        config = LLMConfig(groq_api_key="test-key")
        local = answer_question(
            self.restaurant,
            "What are your timings?",
            llm_config=config,
            llm_opener=fake_opener,
        )
        self.assertIn("11:00 AM", local)
        self.assertEqual(calls, [])

        unknown = answer_question(
            self.restaurant,
            "Can you arrange a birthday decoration with balloons?",
            llm_config=config,
            llm_opener=fake_opener,
        )
        self.assertEqual(unknown, "Please contact the restaurant for that.")
        self.assertEqual(len(calls), 1)
        self.assertIn("api.groq.com", calls[0])

    def test_gemini_backup_when_groq_fails(self):
        def fake_opener(request, timeout=0):
            if "groq" in request.full_url:
                raise TimeoutError("groq timeout")
            payload = {
                "candidates": [
                    {"content": {"parts": [{"text": "Gemini backup answer"}]}}
                ]
            }
            return FakeResponse(json.dumps(payload).encode())

        config = LLMConfig(groq_api_key="g", gemini_api_key="m")
        answer = ask_llm(
            config,
            self.restaurant,
            "Unknown open question?",
            opener=fake_opener,
        )
        self.assertEqual(answer, "Gemini backup answer")

    def test_no_key_uses_safe_fallback(self):
        answer = answer_question(
            self.restaurant,
            "Do you have a swimming pool?",
            llm_config=LLMConfig(),
        )
        self.assertIn("don't have that information", answer)


if __name__ == "__main__":
    unittest.main()
