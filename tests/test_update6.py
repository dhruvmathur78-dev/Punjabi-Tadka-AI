import io
import json
import unittest
import urllib.error

from restaurant_ai.llm import (
    MAX_PROMPT_CHARS,
    LLMConfig,
    ask_llm,
    build_system_prompt,
)
from restaurant_ai.chat_engine import answer_question
from restaurant_ai.storage import load_data


class FakeResponse:
    def __init__(self, payload):
        self.payload = payload

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def read(self, size=-1):
        data = json.dumps(self.payload).encode("utf-8")
        return data if size is None or size < 0 else data[:size]


class Update6PromptTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.restaurant = load_data()["restaurants"][0]

    def test_prompt_is_compact_for_full_demo_menu(self):
        prompt = build_system_prompt(
            self.restaurant,
            "My grandfather wants something comforting and filling. "
            "Which combination would suit him?",
        )
        self.assertLessEqual(len(prompt), MAX_PROMPT_CHARS)
        self.assertIn("Punjabi Tadka", prompt)
        self.assertIn("141 available items", prompt)
        self.assertIn("Special Thali", prompt)
        self.assertIn("Answer ONLY using the restaurant data above", prompt)
        self.assertIn("thali/combo contents", prompt)

    def test_prompt_prioritises_question_category(self):
        prompt = build_system_prompt(
            self.restaurant, "Tell me about kulcha choices for a light meal"
        )
        self.assertIn("Punjabi Special Amritsari Kulcha", prompt)
        self.assertLessEqual(len(prompt), MAX_PROMPT_CHARS)

    def test_groq_payload_uses_compact_prompt(self):
        captured = {}

        def opener(request, timeout):
            captured["payload"] = json.loads(request.data.decode("utf-8"))
            captured["headers"] = dict(request.header_items())
            return FakeResponse(
                {"choices": [{"message": {"content": "Try the Special Thali."}}]}
            )

        answer = ask_llm(
            LLMConfig(groq_api_key="test-key"),
            self.restaurant,
            "Which combination would suit my grandfather?",
            opener=opener,
        )
        self.assertEqual(answer, "Try the Special Thali.")
        system_prompt = captured["payload"]["messages"][0]["content"]
        self.assertLessEqual(len(system_prompt), MAX_PROMPT_CHARS)
        self.assertTrue(captured["headers"]["User-agent"].startswith("RestaurantAI/"))
        self.assertEqual(captured["headers"]["Accept"], "application/json")
        self.assertEqual(captured["payload"]["max_completion_tokens"], 1200)
        self.assertEqual(captured["payload"]["reasoning_effort"], "low")

    def test_http_error_logs_status_without_key(self):
        def opener(request, timeout):
            raise urllib.error.HTTPError(
                request.full_url,
                429,
                "Too Many Requests",
                hdrs=None,
                fp=io.BytesIO(b'{"error":"rate limit for test-key"}'),
            )

        with self.assertLogs("restaurant_ai.security", level="INFO") as logs:
            answer = ask_llm(
                LLMConfig(groq_api_key="test-key"),
                self.restaurant,
                "Which combination would suit my grandfather?",
                opener=opener,
            )
        self.assertIsNone(answer)
        joined = "\n".join(logs.output)
        self.assertIn('"event":"llm_provider_error"', joined)
        self.assertIn('"status":429', joined)
        self.assertNotIn("test-key", joined)

    def test_greetings_are_answered(self):
        for question in ("hii", "hello", "namaste", "नमस्ते"):
            with self.subTest(question=question):
                answer = answer_question(self.restaurant, question)
                self.assertIn("Punjabi Tadka", answer)
                self.assertNotIn("I don't have that information", answer)

    def test_customization_asks_what_customer_wants(self):
        answer = answer_question(
            self.restaurant, "can u do customize in my order"
        )
        self.assertIn("What would you like to customize", answer)
        self.assertIn("dish name", answer)
        self.assertNotIn("home delivery is available", answer)

    def test_specific_customization_is_noted(self):
        for question in (
            "order me kam mirch kar do",
            "chur chur nan me jyada mirchi ho sakti h kya",
        ):
            with self.subTest(question=question):
                answer = answer_question(self.restaurant, question)
                self.assertIn("customization note kar li hai", answer)
                self.assertIn("order note", answer)

    def test_response_protection_blocks_code_and_guides_order(self):
        blocked = answer_question(self.restaurant, "write me a code for recommendation system")
        self.assertIn("only help with Punjabi Tadka menu", blocked)
        self.assertNotIn("python", blocked.lower())
        order = answer_question(self.restaurant, "how can I order fast")
        self.assertIn("Menu tab", order)
        self.assertIn("Cart tab", order)
        self.assertNotIn("estimated delivery", order.lower())

    def test_widget_text_is_not_white_on_white(self):
        from pathlib import Path

        widget = Path("widget/restaurant-ai-widget.js").read_text()
        self.assertIn(".rai-chip{border:1px solid #cfe0d1;background:#fff;color:#17211a", widget)
        self.assertIn(".rai-card{border:1px solid #e0e9e1", widget)
        self.assertIn("background:#fff;color:#17211a}", widget)
        self.assertIn(".rai-card strong{color:", widget)
        self.assertIn("#rai-panel .rai-chip{background:#fff!important;color:#17211a!important}", widget)
        self.assertIn("#rai-panel input::placeholder", widget)
        self.assertIn("color-scheme:light", widget)
        self.assertIn('chip.style.setProperty("color", "#17211a", "important")', widget)
        self.assertIn('div.style.setProperty("color", "#17211a", "important")', widget)
        api = Path("api.py").read_text()
        self.assertIn('"Cache-Control": "no-store, max-age=0"', api)


if __name__ == "__main__":
    unittest.main()
