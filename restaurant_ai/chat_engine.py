"""Chat brain for Restaurant AI.

This file has no Streamlit code. That is deliberate: the same brain can be
used by the standalone app now and by a website widget/API later.

Update 2 smart-chat rule:
1. Answer locally from the restaurant's own data first (free, fast, exact).
   This covers menu, filters, recommendations, timings, location, parking,
   contact, booking, delivery, FAQs, and Hindi/Hinglish keywords.
2. Only if local data cannot answer, ask the free LLM layer (Groq first,
   Gemini backup) with a strict "answer only from this data" prompt.
3. If no API key is configured or the API fails/limit is hit, use a safe
   local fallback instead of inventing an answer.
"""

from __future__ import annotations

import re
from typing import Any, Callable

from restaurant_ai.llm import LLMConfig, ask_llm


def _profile(restaurant: dict[str, Any]) -> dict[str, Any]:
    return restaurant.get("profile", {})


def _menu(restaurant: dict[str, Any]) -> list[dict[str, Any]]:
    return [item for item in restaurant.get("menu", []) if item.get("available", True)]


def _contains(text: str, words: list[str]) -> bool:
    for word in words:
        if " " in word or "-" in word or not word.isascii():
            if word in text:
                return True
        elif re.search(rf"\b{re.escape(word)}s?\b", text):
            return True
    return False


def _language(question: str) -> str:
    """Return 'hindi', 'hinglish', or 'english' for simple local replies."""

    if re.search(r"[\u0900-\u097F]", question):
        return "hindi"
    hinglish_words = [
        "kya", "hai", "hain", "dikhao", "batao", "kitna", "kitne", "kahan",
        "kab", "khulta", "band", "sasta", "teekha", "sabse", "accha",
        "chahiye", "mujhe", "hum", "ke liye", "wala", "wali", "kar",
        "sakte", "sakta", "sakti", "mirch", "mirchi", "pyaaz", "lahsun", "bina", "kam", "jyada", "zyada",
    ]
    return "hinglish" if _contains(question, hinglish_words) else "english"


def _money(value: float) -> str:
    return f"₹{int(value)}" if float(value).is_integer() else f"₹{value:.2f}"


def format_price(item: dict[str, Any]) -> str:
    try:
        price = float(item.get("price") or 0)
        half = float(item.get("price_half") or 0)
        full = float(item.get("price_full") or 0)
    except (TypeError, ValueError):
        price = half = full = 0
    if half > 0 and full > 0:
        return f"Half {_money(half)} / Full {_money(full)}"
    if price <= 0:
        if str(item.get("description", "")).strip().lower() == "price: mrp":
            return "MRP"
        return "price not added yet"
    return _money(price)


def _price_value(item: dict[str, Any]) -> float:
    try:
        return float(item.get("price") or 0)
    except (TypeError, ValueError):
        return 0


def format_dish(item: dict[str, Any]) -> str:
    veg = "Veg" if item.get("veg", True) else "Non-veg"
    popular = " ⭐ popular" if item.get("popular") else ""
    raw_description = str(item.get("description") or "").strip()
    description = (
        f" — {raw_description}"
        if raw_description and raw_description.lower() not in {"half / full", "price: mrp"}
        else ""
    )
    return (
        f"**{item.get('name', 'Dish')}** ({item.get('category', 'Menu')}, {veg}, "
        f"{item.get('spice_level', 'Medium')} spice) — {format_price(item)}{popular}{description}"
    )


def _dish_list(items: list[dict[str, Any]], empty_message: str) -> str:
    if not items:
        return empty_message
    return "\n".join(f"- {format_dish(item)}" for item in items)


def _find_dish(menu: list[dict[str, Any]], question: str) -> dict[str, Any] | None:
    # Longest name first, so "Paneer Butter Masala" wins over "Paneer".
    for item in sorted(menu, key=lambda dish: len(str(dish.get("name", ""))), reverse=True):
        name = str(item.get("name", "")).strip().lower()
        if name and name in question:
            return item
    return None


def _faq_answer(restaurant: dict[str, Any], question: str) -> str | None:
    best_answer = None
    best_score = 0
    for faq in restaurant.get("faqs", []):
        keywords = [
            keyword.strip().lower()
            for keyword in str(faq.get("keywords", "")).split(",")
            if keyword.strip()
        ]
        faq_question = str(faq.get("question", "")).lower()
        score = sum(1 for keyword in keywords if keyword in question)
        if faq_question and faq_question.rstrip("?") in question:
            score += 3
        if score > best_score:
            best_score = score
            best_answer = faq.get("answer")
    return str(best_answer) if best_score and best_answer else None


def _parse_filters(question: str) -> dict[str, Any]:
    """Extract veg/spice/category/price preferences from English/Hinglish."""

    filters: dict[str, Any] = {}

    if _contains(question, ["non-veg", "non veg", "chicken", "mutton", "egg", "fish", "मांसाहारी"]):
        filters["veg"] = False
    elif _contains(question, ["veg", "vegetarian", "shakahari", "शाकाहारी"]):
        filters["veg"] = True

    if _contains(question, ["less spicy", "kam teekha", "kam tikha", "mild", "not spicy", "कम तीखा"]):
        filters["spice_level"] = "Mild"
    elif _contains(question, ["spicy", "teekha", "tikha", "hot", "तीखा"]):
        filters["spice_level"] = "Spicy"
    elif _contains(question, ["medium spice", "medium teekha"]):
        filters["spice_level"] = "Medium"

    category_words = {
        "Thali": ["thali"],
        "Combo": ["combo"],
        "Kulcha": ["kulcha"],
        "Paneer Spl. Gravy": ["paneer gravy", "paneer dish", "paneer sabzi"],
        "Dal's": ["dal", "daal"],
        "Vegetable Special": ["vegetable", "sabzi", "sabji"],
        "Starters": ["starter", "starters"],
        "Street Food": ["street food", "momos", "chowmien", "pav bhaji", "bhatura"],
        "Sandwich": ["sandwich"],
        "Pizza": ["pizza"],
        "Burger": ["burger", "fries"],
        "Salad": ["salad"],
        "Roti": ["roti", "naan", "parantha", "paratha", "bread"],
        "Raita": ["raita"],
        "Rice": ["rice", "biryani", "pulao", "chawal"],
        "Soups": ["soup"],
        "Dessert": ["dessert", "sweet", "mithaas", "ice cream", "gulab jamun", "मिठाई"],
        "Shakes": ["shake", "shakes"],
        "Beverages": ["drink", "beverage", "beverages", "juice", "coffee", "chai", "lassi"],
        "Papad": ["papad"],
        "Main Course": ["main course", "main", "dinner", "lunch", "khana"],
    }
    for category, words in category_words.items():
        if _contains(question, words):
            filters["category"] = category
            break

    between = re.search(
        r"between\s*₹?\s*(\d+(?:\.\d+)?)\s*(?:and|to|-)\s*₹?\s*(\d+(?:\.\d+)?)",
        question,
    )
    under = re.search(
        r"(?:under|below|less than|within|budget(?: of)?|kam se kam nahi|"
        r"₹?\s*\d+\s*(?:ke andar|tak))\s*₹?\s*(\d+(?:\.\d+)?)?",
        question,
    )
    # Simpler, reliable under/budget patterns:
    under_match = re.search(
        r"(?:under|below|less than|within|budget(?: of)?)\s*₹?\s*(\d+(?:\.\d+)?)",
        question,
    ) or re.search(r"₹?\s*(\d+(?:\.\d+)?)\s*(?:ke andar|tak|rupees tak)", question)
    above_match = re.search(
        r"(?:above|over|more than)\s*₹?\s*(\d+(?:\.\d+)?)", question
    )

    if between:
        filters["min_price"] = float(between.group(1))
        filters["max_price"] = float(between.group(2))
    else:
        if under_match:
            filters["max_price"] = float(under_match.group(1))
        if above_match:
            filters["min_price"] = float(above_match.group(1))

    if _contains(question, ["popular", "most preferred", "best", "famous", "special", "sabse accha", "sabse best", "लोकप्रिय", "सबसे अच्छा"]):
        filters["popular"] = True
    if _contains(question, ["cheapest", "sasta", "sabse sasta", "low price", "सस्ता"]):
        filters["sort"] = "price_low"
    if _contains(question, ["expensive", "premium", "mehenga", "महंगा"]):
        filters["sort"] = "price_high"

    return filters


def _apply_filters(
    menu: list[dict[str, Any]], filters: dict[str, Any]
) -> list[dict[str, Any]]:
    items = list(menu)
    if "veg" in filters:
        items = [item for item in items if bool(item.get("veg", True)) == filters["veg"]]
    if "spice_level" in filters:
        items = [
            item
            for item in items
            if str(item.get("spice_level", "")).lower() == filters["spice_level"].lower()
        ]
    if "category" in filters:
        category_items = [
            item
            for item in items
            if str(item.get("category", "")).lower() == filters["category"].lower()
        ]
        # If the admin used a slightly different category name, do not hide
        # every dish; fall back to the other filters.
        if category_items:
            items = category_items
    if "max_price" in filters:
        items = [
            item for item in items if 0 < _price_value(item) <= filters["max_price"]
        ]
    if "min_price" in filters:
        items = [item for item in items if _price_value(item) >= filters["min_price"]]
    if filters.get("popular"):
        popular = [item for item in items if item.get("popular")]
        if popular:
            items = popular

    if filters.get("sort") == "price_low":
        items.sort(key=lambda item: (_price_value(item) <= 0, _price_value(item)))
    elif filters.get("sort") == "price_high":
        items.sort(key=_price_value, reverse=True)
    else:
        # Popular dishes first, then main dishes before extras/sides.
        category_rank = {
            "Thali": 0, "Combo": 1, "Kulcha": 2, "Paneer Spl. Gravy": 3,
            "Dal's": 4, "Vegetable Special": 5, "Starters": 6,
            "Street Food": 7, "Sandwich": 8, "Pizza": 9, "Burger": 10,
            "Main Course": 11, "Soups": 12, "Salad": 13, "Rice": 14,
            "Roti": 15, "Raita": 16, "Shakes": 17, "Beverages": 18,
            "Dessert": 19, "Papad": 20,
        }
        items.sort(
            key=lambda item: (
                not bool(item.get("popular")),
                str(item.get("name", "")).lower().startswith("extra "),
                category_rank.get(str(item.get("category") or ""), 12),
                _price_value(item) <= 0,
                _price_value(item),
            )
        )
    return items


def _recommend(
    menu: list[dict[str, Any]], question: str, filters: dict[str, Any]
) -> list[dict[str, Any]]:
    items = _apply_filters(menu, filters)
    if not items:
        return []

    def score(item: dict[str, Any]) -> float:
        value = 0.0
        if item.get("popular"):
            value += 5
        category = str(item.get("category", "")).lower()
        if _contains(question, ["family", "group", "people", "log", "dinner", "lunch"]):
            if category in {"thali", "combo", "main course"}:
                value += 4
            if "paneer" in category or "dal" in category:
                value += 2
            if category in {"roti", "kulcha"}:
                value += 1
        if _contains(question, ["starter", "snack", "light"]):
            if category in {"starters", "soups", "street food", "salad"}:
                value += 3
        price = _price_value(item)
        if price > 0:
            value += max(0, 2 - price / 300)
        return value

    return sorted(items, key=score, reverse=True)[:5]


def _greeting_answer(name: str, question: str, language: str) -> str | None:
    """Answer pure greetings, including repeated-letter forms like 'hii'."""

    cleaned = re.sub(r"[^a-z\u0900-\u097f ]+", " ", question).strip()
    cleaned = " ".join(cleaned.split())
    greeting = re.fullmatch(
        r"(hi+|hello+|hey+|namaste|namaskar|ram ram|sat sri akal|"
        r"good morning|good afternoon|good evening|नमस्ते|नमस्कार)"
        r"( ji| sir| madam| bhaiya| didi)?",
        cleaned,
    )
    if not greeting:
        return None
    if language == "hindi" or cleaned in {"नमस्ते", "नमस्कार"}:
        return (
            f"नमस्ते! **{name}** में आपका स्वागत है। "
            "मेनू, लोकप्रिय डिश, समय, लोकेशन, पार्किंग, ऑर्डर या बुकिंग के बारे में पूछिए।"
        )
    if cleaned.startswith(("namaste", "namaskar", "ram ram", "sat sri")):
        return (
            f"Namaste! Welcome to **{name}**. "
            "Menu, popular dishes, timings, location, parking, order ya booking ke baare mein poochiye."
        )
    return (
        f"Hello! Welcome to **{name}**. "
        "Ask me about our menu, popular dishes, timings, location, parking, order, or booking."
    )


def _customization_answer(question: str, language: str) -> str | None:
    """Handle order-customisation conversation before generic menu/FAQ rules."""

    custom_words = [
        "customize", "customise", "customization", "customisation",
        "modify", "modification", "less spicy", "more spicy", "extra spicy",
        "kam mirch", "mirch kam", "kam mirchi", "mirchi kam", "jyada mirch", "mirch jyada", "jyada mirchi", "mirchi jyada", "zyada mirch", "mirch zyada", "zyada mirchi", "mirchi zyada", "kam teekha", "teekha kam", "zyada teekha", "jyada teekha",
        "no onion", "without onion", "bina pyaaz", "no garlic",
        "without garlic", "bina lahsun", "no onion garlic", "jain",
        "extra cheese", "extra butter", "less oil", "kam tel", "less salt",
        "kam namak", "without coriander", "bina dhaniya", "कस्टमाइज",
        "कम मिर्च", "बिना प्याज", "बिना लहसुन",
    ]
    if not _contains(question, custom_words):
        return None

    specific = _contains(
        question,
        [
            "less spicy", "more spicy", "extra spicy", "kam mirch",
            "mirch kam", "kam mirchi", "mirchi kam", "jyada mirch",
            "mirch jyada", "jyada mirchi", "mirchi jyada", "zyada mirch",
            "mirch zyada", "zyada mirchi", "mirchi zyada", "kam teekha",
            "teekha kam", "zyada teekha", "jyada teekha",
            "no onion", "without onion", "bina pyaaz", "no garlic",
            "without garlic", "bina lahsun", "no onion garlic", "jain",
            "extra cheese", "extra butter", "less oil", "kam tel",
            "less salt", "kam namak", "without coriander", "bina dhaniya",
            "कम मिर्च", "बिना प्याज", "बिना लहसुन",
        ],
    )

    if language == "hindi":
        if specific:
            return (
                "ज़रूर, आपकी यह customization नोट कर ली है। कृपया ऑर्डर करते समय "
                "इसे order note में भी लिख दें, ताकि restaurant confirm कर सके। "
                "क्या आप किसी खास dish के लिए यह बदलाव चाहते हैं?"
            )
        return (
            "ज़रूर, हम आपकी पसंद नोट कर सकते हैं। आप किस तरह की customization चाहते हैं — "
            "कम/ज़्यादा तीखा, बिना प्याज़, बिना लहसुन, Jain, extra cheese/butter, या कुछ और? "
            "कृपया dish का नाम भी बता दीजिए। Final confirmation restaurant करेगा।"
        )
    if language == "hinglish":
        if specific:
            return (
                "Sure, aapki yeh customization note kar li hai. Order karte time "
                "ise order note mein bhi likh dijiye, taaki restaurant confirm kar sake. "
                "Kya aap kisi khaas dish ke liye yeh change chahte hain?"
            )
        return (
            "Sure, hum aapki preference note kar sakte hain. Aap kis type ki customization chahte hain — "
            "kam/zyada teekha, bina pyaaz, bina lahsun, Jain, extra cheese/butter, ya kuch aur? "
            "Dish ka naam bhi bata dijiye. Final confirmation restaurant karega."
        )
    if specific:
        return (
            "Sure, I have noted that customization. Please also write it in the "
            "order note when you place your order so the restaurant can confirm it. "
            "Which dish would you like this change for?"
        )
    return (
        "Sure, we can note your preference. What would you like to customize — "
        "less/more spicy, no onion, no garlic, Jain, extra cheese/butter, or something else? "
        "Please also tell me the dish name. The restaurant will give the final confirmation."
    )


def _local_answer(restaurant: dict[str, Any], question: str) -> str | None:
    profile = _profile(restaurant)
    menu = _menu(restaurant)
    name = profile.get("name") or "this restaurant"
    q = " ".join(question.strip().lower().split())
    language = _language(q)

    if not q:
        return "Please ask me something about the menu, timings, location, or FAQs."

    greeting = _greeting_answer(name, q, language)
    if greeting:
        return greeting

    customization = _customization_answer(q, language)
    if customization:
        return customization

    dish = _find_dish(menu, q)
    if dish:
        return format_dish(dish)

    filters = _parse_filters(q)
    wants_recommendation = _contains(
        q,
        [
            "recommend", "suggest", "suggestion", "what should", "kya khau",
            "kya khaun", "kya order", "best for", "accha kya hai",
            "family", "dinner", "lunch", "breakfast",
        ],
    )
    wants_menu = _contains(
        q,
        [
            "menu", "dishes", "dish", "food", "eat", "khana", "dikhao",
            "मेनू", "खाना", "starter", "soup", "main course", "bread",
            "dessert", "drink", "veg", "vegetarian", "shakahari",
            "non-veg", "non veg", "spicy", "teekha", "mild", "sasta",
            "cheapest", "under", "below", "budget",
        ],
    )

    if wants_recommendation:
        items = _recommend(menu, q, filters)
        if language == "hindi":
            heading = f"**{name}** के लिए मेरी सिफारिश:"
        elif language == "hinglish":
            heading = f"**{name}** ke liye meri recommendation:"
        else:
            heading = f"My recommendation at **{name}**:"
        return heading + "\n" + _dish_list(
            items, "No dish matches that choice in the menu added by the admin."
        )

    if _contains(q, ["popular", "most preferred", "best dish", "speciality", "specialty", "famous", "sabse accha", "sabse best", "लोकप्रिय", "सबसे अच्छा"]):
        items = _apply_filters(menu, {**filters, "popular": True})
        if language == "hindi":
            heading = f"**{name}** की सबसे लोकप्रिय डिश:"
        elif language == "hinglish":
            heading = f"**{name}** ki sabse popular dishes:"
        else:
            heading = f"Most preferred dishes at **{name}**:"
        return heading + "\n" + _dish_list(
            items, "The admin has not marked any popular dishes yet."
        )

    if wants_menu and filters:
        items = _apply_filters(menu, filters)
        if "max_price" in filters and len(filters) <= 3:
            heading = f"Dishes at **{name}** under ₹{int(filters['max_price'])}:"
        elif language == "hindi":
            heading = f"**{name}** का मेनू:"
        elif language == "hinglish":
            heading = f"**{name}** ka menu:"
        else:
            heading = f"**{name} — Menu:**"
        answer = heading + "\n" + _dish_list(
            items[:20], "No dishes match that choice in the menu added by the admin."
        )
        if len(items) > 20:
            answer += (
                f"\n\n+ {len(items) - 20} more matching items. "
                "Ask for a category like kulcha, paneer, thali, or starters to narrow it."
            )
        return answer

    if wants_menu:
        if language == "hindi":
            heading = f"**{name}** का मेनू:"
        elif language == "hinglish":
            heading = f"**{name}** ka menu:"
        else:
            heading = f"**{name} — Menu:**"
        if len(menu) > 30:
            counts: dict[str, int] = {}
            for item in menu:
                category = str(item.get("category") or "Menu")
                counts[category] = counts.get(category, 0) + 1
            category_lines = "\n".join(
                f"- **{category}** ({count} items)"
                for category, count in counts.items()
            )
            popular = [item for item in menu if item.get("popular")][:5]
            return (
                heading
                + f"\nWe have **{len(menu)} items**. Choose a category:\n"
                + category_lines
                + "\n\nPopular right now:\n"
                + _dish_list(popular, "")
                + "\n\nAsk like: `Show kulcha menu`, `Paneer dishes under 200`, "
                "or `Family dinner ke liye recommend karo`."
            )
        return heading + "\n" + _dish_list(
            _apply_filters(menu, {}), "The admin has not added the menu yet."
        )

    if _contains(q, ["time", "timing", "open", "close", "closing", "opening", "hours", "kab khulta", "kab band", "samay", "समय", "खुल", "बंद"]):
        opening = profile.get("opening_time") or "not added yet"
        closing = profile.get("closing_time") or "not added yet"
        if language == "hindi":
            return f"**{name}** सुबह/दिन में **{opening}** खुलता है और **{closing}** बंद होता है।"
        if language == "hinglish":
            return f"**{name}** **{opening}** khulta hai aur **{closing}** band hota hai."
        return f"**{name}** opens at **{opening}** and closes at **{closing}**."

    if _contains(q, ["parking", "car", "bike", "vehicle", "पार्किंग"]):
        if profile.get("parking"):
            details = profile.get("parking_details") or "Parking is available."
            return f"Yes. {details}" if language == "english" else f"Haan. {details}"
        return f"Parking information for **{name}** has not been added by the admin yet."

    if _contains(q, ["address", "location", "where", "reach", "map", "direction", "kahan", "pata", "कहाँ", "पता"]):
        address = profile.get("address") or "Address not added yet."
        location_url = profile.get("location_url")
        answer = f"**{name}** is located at: {address}"
        if location_url:
            answer += f"\n\n[Open location]({location_url})"
        return answer

    if _contains(q, ["phone", "contact", "call", "whatsapp", "number", "email", "sampark"]):
        parts = []
        if profile.get("phone"):
            parts.append(f"Phone/WhatsApp: **{profile['phone']}**")
        if profile.get("email"):
            parts.append(f"Email: **{profile['email']}**")
        return "\n".join(parts) if parts else f"Contact details for **{name}** are not added yet."

    if _contains(q, ["book", "booking", "table", "reservation", "reserve", "बुकिंग"]):
        if profile.get("table_booking"):
            return profile.get("booking_details") or f"Please contact **{name}** to book a table."
        return f"Table booking information for **{name}** has not been added by the admin yet."

    if _contains(q, ["delivery", "deliver", "home delivery", "डिलीवरी"]):
        if profile.get("home_delivery"):
            return f"Yes, **{name}** offers home delivery. Please contact the restaurant to order."
        return f"Home delivery information for **{name}** has not been added by the admin yet."

    if _contains(q, ["seating", "seat", "capacity", "people can sit"]):
        capacity = profile.get("seating_capacity")
        if capacity:
            return f"**{name}** has seating capacity for about **{capacity} people**."
        return f"Seating capacity for **{name}** has not been added yet."

    if _contains(q, ["rating", "review", "rated"]):
        rating = profile.get("rating")
        return f"**{name}** has a rating of **{rating}**." if rating else f"Rating for **{name}** is not added yet."

    if _contains(q, ["about", "what is", "tell me about"]):
        description = profile.get("description")
        if description:
            return description
        return f"**{name}** is a {profile.get('type', 'restaurant')}."

    return _faq_answer(restaurant, q)


def _fallback(restaurant: dict[str, Any], question: str) -> str:
    profile = _profile(restaurant)
    name = profile.get("name") or "this restaurant"
    language = _language(question.lower())
    if language == "hindi":
        return (
            f"मुझे **{name}** के बारे में यह जानकारी अभी नहीं मिली। "
            "कृपया मेनू, लोकप्रिय डिश, समय, लोकेशन, पार्किंग, संपर्क, डिलीवरी या टेबल बुकिंग के बारे में पूछिए।"
        )
    if language == "hinglish":
        return (
            f"Mujhe **{name}** ke baare mein ye information abhi nahi mili. "
            "Menu, popular dish, timing, location, parking, contact, delivery ya table booking ke baare mein poochiye."
        )
    return (
        f"I don't have that information for **{name}** yet. "
        "Please ask about the menu, popular dishes, timings, location, parking, "
        "contact, delivery, or table booking — or contact the restaurant directly."
    )


def answer_question(
    restaurant: dict[str, Any],
    question: str,
    history: list[dict[str, str]] | None = None,
    llm_config: LLMConfig | None = None,
    llm_opener: Callable[..., Any] | None = None,
) -> str:
    """Answer one customer question: local data first, free LLM second."""

    local = _local_answer(restaurant, question)
    if local:
        return local

    llm_answer = ask_llm(
        llm_config,
        restaurant,
        question,
        history=history,
        opener=llm_opener,
    )
    if llm_answer:
        return llm_answer

    return _fallback(restaurant, question)
