"""Chat brain for Restaurant AI.

This file has no Streamlit code. That is deliberate: the same brain can be
used by the standalone app now and by a website widget/API later.

Update 1 answers from the restaurant's own data only (no API key needed).
In Update 2, questions this file cannot answer can be sent to a free LLM
(Groq/Gemini), while simple questions keep answering from data for free.
"""

from __future__ import annotations

import re
from typing import Any


def _profile(restaurant: dict[str, Any]) -> dict[str, Any]:
    return restaurant.get("profile", {})


def _menu(restaurant: dict[str, Any]) -> list[dict[str, Any]]:
    return [item for item in restaurant.get("menu", []) if item.get("available", True)]


def _contains(text: str, words: list[str]) -> bool:
    for word in words:
        if " " in word or "-" in word:
            if word in text:
                return True
        elif re.search(rf"\b{re.escape(word)}s?\b", text):
            return True
    return False


def format_price(item: dict[str, Any]) -> str:
    try:
        price = float(item.get("price") or 0)
    except (TypeError, ValueError):
        price = 0
    if price <= 0:
        return "price not added yet"
    if price.is_integer():
        return f"₹{int(price)}"
    return f"₹{price:.2f}"


def format_dish(item: dict[str, Any]) -> str:
    veg = "Veg" if item.get("veg", True) else "Non-veg"
    popular = " ⭐ popular" if item.get("popular") else ""
    description = f" — {item['description']}" if item.get("description") else ""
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


def answer_question(restaurant: dict[str, Any], question: str) -> str:
    """Answer one customer question using only this restaurant's data."""

    profile = _profile(restaurant)
    menu = _menu(restaurant)
    name = profile.get("name") or "this restaurant"
    q = " ".join(question.strip().lower().split())

    if not q:
        return "Please ask me something about the menu, timings, location, or FAQs."

    if _contains(q, ["hello", "hi", "hey", "namaste"]):
        return (
            f"Hello! Welcome to **{name}**. Ask me about our menu, popular dishes, "
            "timings, location, parking, or booking."
        )

    # A named dish, e.g. "What is the price of Paneer Tikka?"
    dish = _find_dish(menu, q)
    if dish:
        return format_dish(dish)

    if _contains(q, ["popular", "most preferred", "best dish", "speciality", "specialty", "famous", "recommend"]):
        popular = [item for item in menu if item.get("popular")]
        return f"Most preferred dishes at **{name}**:\n" + _dish_list(
            popular, "The admin has not marked any popular dishes yet."
        )

    # Price filter, e.g. "veg dishes under 300" / "below ₹200".
    price_match = re.search(r"(?:under|below|less than|within)\s*₹?\s*(\d+(?:\.\d+)?)", q)
    if price_match:
        limit = float(price_match.group(1))
        items = [
            item
            for item in menu
            if 0 < float(item.get("price") or 0) <= limit
        ]
        if "non-veg" in q or "non veg" in q:
            items = [item for item in items if not item.get("veg", True)]
        elif "veg" in q:
            items = [item for item in items if item.get("veg", True)]
        return f"Dishes at **{name}** under ₹{int(limit)}:\n" + _dish_list(
            items, "No dishes match that price in the menu added by the admin."
        )

    if _contains(q, ["non-veg", "non veg", "chicken", "mutton", "egg", "fish"]):
        items = [item for item in menu if not item.get("veg", True)]
        if not items:
            return f"**{name}** has no non-veg dishes in its menu."
        return f"Non-veg dishes at **{name}**:\n" + _dish_list(items, "")

    if _contains(q, ["veg", "vegetarian"]):
        items = [item for item in menu if item.get("veg", True)]
        return f"Veg dishes at **{name}**:\n" + _dish_list(
            items, "No veg dishes have been added yet."
        )

    if _contains(q, ["menu", "dishes", "food", "eat", "starter", "soup", "main course", "bread", "dessert", "drink"]):
        category_items = [
            item
            for item in menu
            if str(item.get("category", "")).lower() in q
        ]
        items = category_items or menu
        heading = "Menu" if not category_items else items[0].get("category", "Menu")
        return f"**{name} — {heading}:**\n" + _dish_list(
            items, "The admin has not added the menu yet."
        )

    if _contains(q, ["time", "timing", "open", "close", "closing", "opening", "hours"]):
        opening = profile.get("opening_time") or "not added yet"
        closing = profile.get("closing_time") or "not added yet"
        return f"**{name}** opens at **{opening}** and closes at **{closing}**."

    if _contains(q, ["parking", "car", "bike", "vehicle"]):
        if profile.get("parking"):
            details = profile.get("parking_details") or "Parking is available."
            return f"Yes. {details}"
        return f"Parking information for **{name}** has not been added by the admin yet."

    if _contains(q, ["address", "location", "where", "reach", "map", "direction"]):
        address = profile.get("address") or "Address not added yet."
        location_url = profile.get("location_url")
        answer = f"**{name}** is located at: {address}"
        if location_url:
            answer += f"\n\n[Open location]({location_url})"
        return answer

    if _contains(q, ["phone", "contact", "call", "whatsapp", "number", "email"]):
        parts = []
        if profile.get("phone"):
            parts.append(f"Phone/WhatsApp: **{profile['phone']}**")
        if profile.get("email"):
            parts.append(f"Email: **{profile['email']}**")
        return "\n".join(parts) if parts else f"Contact details for **{name}** are not added yet."

    if _contains(q, ["book", "booking", "table", "reservation", "reserve"]):
        if profile.get("table_booking"):
            return profile.get("booking_details") or f"Please contact **{name}** to book a table."
        return f"Table booking information for **{name}** has not been added by the admin yet."

    if _contains(q, ["delivery", "deliver", "home delivery"]):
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

    faq = _faq_answer(restaurant, q)
    if faq:
        return faq

    return (
        f"I don't have that information for **{name}** yet. "
        "Please ask about the menu, popular dishes, timings, location, parking, "
        "contact, delivery, or table booking — or contact the restaurant directly."
    )
