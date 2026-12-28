"""Public API service logic for Restaurant AI (Update 4).

This module is framework-free so it can be tested without FastAPI and reused
by any backend. api.py is a thin FastAPI wrapper around these functions.

Security rules:
- Only public restaurant profile/menu/FAQ data is returned.
- Order prices are always recalculated from the restaurant menu on the
  server; prices sent by a website/browser are never trusted.
- Admin users, passwords, API keys, and other restaurants' records are
  never returned.
"""

from __future__ import annotations

import os
import re
from datetime import date, datetime, time
from pathlib import Path
from typing import Any

from restaurant_ai.chat_engine import answer_question
from restaurant_ai.llm import DEFAULT_GEMINI_MODEL, DEFAULT_GROQ_MODEL, LLMConfig
from restaurant_ai.orders import (
    add_to_cart,
    cart_items,
    cart_total,
    dish_variants,
    validate_booking,
)
from restaurant_ai import db as tenant_db
from restaurant_ai.records import BOOKINGS_FILE, ORDERS_FILE, create_booking, create_order
from restaurant_ai.storage import get_restaurant, load_data


class ApiError(ValueError):
    """Validation error with an HTTP-friendly status code."""

    def __init__(self, message: str, status_code: int = 400):
        super().__init__(message)
        self.status_code = status_code


def _restaurant_or_404(restaurant_id: str, data: dict[str, Any] | None = None) -> dict[str, Any]:
    if data is not None:
        restaurant = get_restaurant(data, restaurant_id)
    else:
        # Update 7: self-service restaurants live in the DB (demo migrated
        # there too); JSON remains the fallback if the DB is unavailable.
        restaurant = tenant_db.get_db_restaurant(restaurant_id)
        if restaurant is None:
            restaurant = get_restaurant(load_data(), restaurant_id)
    if not restaurant:
        raise ApiError("Restaurant not found. Please check the restaurant ID.", 404)
    if restaurant.get("enabled") is False:
        raise ApiError("This restaurant's AI is currently switched off.", 403)
    return restaurant


def _llm_config_for(restaurant: dict[str, Any]) -> LLMConfig:
    """Owner's own key first; env key only for demo/super-owned restaurants."""
    saved = tenant_db.decrypt_api_key(str(restaurant.get("id") or ""))
    if saved:
        provider, key = saved
        return LLMConfig(
            groq_api_key=key if provider == "groq" else "",
            groq_model=os.getenv("GROQ_MODEL", DEFAULT_GROQ_MODEL),
            gemini_api_key=key if provider == "gemini" else "",
            gemini_model=os.getenv("GEMINI_MODEL", DEFAULT_GEMINI_MODEL),
        )
    if restaurant.get("is_demo") or not restaurant.get("owner_id"):
        return _llm_config_from_env()
    return LLMConfig()  # No own key yet: local answers only, never Dhruv's key.


def public_restaurant(
    restaurant_id: str, data: dict[str, Any] | None = None
) -> dict[str, Any]:
    restaurant = _restaurant_or_404(restaurant_id, data)
    profile_keys = (
        "name", "tagline", "type", "description", "opening_time", "closing_time",
        "address", "location_url", "phone", "email", "rating", "seating_capacity",
        "parking", "parking_details", "home_delivery", "table_booking", "booking_details", "timezone",
    )
    menu_keys = (
        "name", "category", "price", "price_half", "price_full", "veg",
        "spice_level", "popular", "available", "description", "image_url",
    )
    menu = []
    for item in restaurant.get("menu", []):
        if not isinstance(item, dict) or item.get("available", True) is not True and str(item.get("available", True)).lower() not in {"true", "1", "yes"}:
            continue
        public_item = {key: item.get(key) for key in menu_keys if key in item}
        public_item["variants"] = [
            {"name": name, "price": price} for name, price in dish_variants(item)
        ]
        menu.append(public_item)
    profile = restaurant.get("profile", {}) or {}
    return {
        "id": restaurant.get("id"),
        "profile": {key: profile.get(key) for key in profile_keys if key in profile},
        "menu": menu,
        "faqs": [
            {key: faq.get(key) for key in ("question", "answer", "keywords") if key in faq}
            for faq in restaurant.get("faqs", [])
            if isinstance(faq, dict)
        ],
    }


def _llm_config_from_env() -> LLMConfig:
    return LLMConfig(
        groq_api_key=os.getenv("GROQ_API_KEY", ""),
        groq_model=os.getenv("GROQ_MODEL", DEFAULT_GROQ_MODEL),
        gemini_api_key=os.getenv("GEMINI_API_KEY", "") or os.getenv("GOOGLE_API_KEY", ""),
        gemini_model=os.getenv("GEMINI_MODEL", DEFAULT_GEMINI_MODEL),
    )


def chat(
    restaurant_id: str,
    question: str,
    history: list[dict[str, Any]] | None = None,
    data: dict[str, Any] | None = None,
) -> dict[str, Any]:
    question = str(question or "").strip()
    if not question:
        raise ApiError("Please enter a question.")
    if len(question) > 1000:
        raise ApiError("Question is too long. Please keep it under 1000 characters.")
    restaurant = _restaurant_or_404(restaurant_id, data)
    safe_history = [
        {"role": str(item.get("role", "")), "content": str(item.get("content", ""))[:1000]}
        for item in (history or [])[-6:]
        if isinstance(item, dict) and item.get("role") in {"user", "assistant"}
    ]
    if data is None:
        tenant_db.bump_usage(restaurant_id, "chat")
    return {
        "restaurant_id": restaurant_id,
        "answer": answer_question(
            restaurant,
            question,
            history=safe_history,
            llm_config=_llm_config_for(restaurant) if data is None else _llm_config_from_env(),
        ),
    }


def _valid_phone(phone: str) -> bool:
    digits = re.sub(r"\D", "", phone)
    return (
        10 <= len(digits) <= 15
        and len(set(digits)) > 1
        and bool(re.fullmatch(r"\+?[0-9][0-9\s\-()]*", phone))
    )


def _clean_text(value: Any) -> str:
    return re.sub(r"[\x00-\x1f\x7f\u202a-\u202e\u2066-\u2069]", "", str(value or "")).strip()


def create_order_request(
    restaurant_id: str,
    customer: dict[str, Any],
    requested_items: list[dict[str, Any]],
    data: dict[str, Any] | None = None,
    orders_path: Path = ORDERS_FILE,
) -> dict[str, Any]:
    restaurant = _restaurant_or_404(restaurant_id, data)
    name = _clean_text(customer.get("name", ""))
    phone = str(customer.get("phone", "")).strip()
    order_type = str(customer.get("order_type", "Pickup")).strip() or "Pickup"
    address = _clean_text(customer.get("address", ""))
    note = _clean_text(customer.get("note", ""))
    if not name or not phone:
        raise ApiError("Please add your name and phone/WhatsApp.")
    if len(name) > 100 or len(address) > 500 or len(note) > 500:
        raise ApiError("Name, address, or note is too long.")
    if not _valid_phone(phone):
        raise ApiError("Please enter a valid phone/WhatsApp number.")
    order_types = {value.lower(): value for value in ("Pickup", "Home delivery", "Dine-in")}
    if order_type.lower() not in order_types:
        raise ApiError("Please choose Pickup, Home delivery, or Dine-in.")
    order_type = order_types[order_type.lower()]
    if order_type == "Home delivery" and not address:
        raise ApiError("Please add the delivery address.")
    if order_type == "Home delivery" and not restaurant.get("profile", {}).get("home_delivery"):
        raise ApiError("Home delivery is not available for this restaurant yet.")
    if not requested_items:
        raise ApiError("Your cart is empty.")
    if len(requested_items) > 50:
        raise ApiError("Too many items in one order request.")

    menu_items = [
        item for item in restaurant.get("menu", [])
        if isinstance(item, dict) and (item.get("available", True) is True or str(item.get("available", True)).lower() in {"true", "1", "yes"})
    ]
    cart: dict[str, dict[str, Any]] = {}
    for requested in requested_items:
        dish_name = str(requested.get("name", "")).strip()
        candidates = [
            item for item in menu_items
            if str(item.get("name", "")).strip().lower() == dish_name.lower()
        ]
        if not candidates:
            raise ApiError(f"Dish not found in this restaurant's menu: {dish_name}")
        variant = str(requested.get("variant", "Regular")).strip() or "Regular"
        category = str(requested.get("category", "")).strip().lower()
        if category:
            candidates = [
                item for item in candidates
                if str(item.get("category", "")).strip().lower() == category
            ]
            if not candidates:
                raise ApiError(f"Dish not found in this category: {dish_name}")
        if len(candidates) > 1:
            variant_matches = [
                item for item in candidates
                if variant.lower() in {name.lower() for name, _ in dish_variants(item)}
            ]
            if len(variant_matches) == 1:
                candidates = variant_matches
            else:
                raise ApiError(
                    f"{dish_name} is available in more than one category. "
                    "Please choose the category and try again."
                )
        item = candidates[0]
        if isinstance(requested.get("quantity", 1), bool):
            raise ApiError(f"Invalid quantity for {dish_name}.")
        try:
            quantity = int(requested.get("quantity", 1))
        except (TypeError, ValueError):
            raise ApiError(f"Invalid quantity for {dish_name}.") from None
        if quantity < 1 or quantity > 50:
            raise ApiError(f"Quantity for {dish_name} must be between 1 and 50.")
        try:
            add_to_cart(cart, item, variant, quantity)
        except ValueError as error:
            raise ApiError(str(error)) from None

    if sum(item["quantity"] for item in cart.values()) > 200:
        raise ApiError("Too many items in one order request. Please contact the restaurant for bulk orders.")
    if cart_total(cart) > 50000:
        raise ApiError("Order total is too large for an online request. Please contact the restaurant.")
    try:
        order = create_order(
            restaurant_id,
            restaurant.get("profile", {}).get("name", restaurant_id),
            {
                "name": name,
                "phone": phone,
                "order_type": order_type,
                "address": address,
                "note": note,
                "source": "website-widget",
                "idempotency_key": str(customer.get("idempotency_key", "")).strip()[:100],
            },
            cart_items(cart),
            cart_total(cart),
            path=orders_path,
        )
    except ValueError as error:
        raise ApiError(str(error), 409) from None
    if data is None:
        tenant_db.bump_usage(restaurant_id, "order")
    return {
        "order_id": order["id"],
        "status": order["status"],
        "total": order["total"],
        "items": order["items"],
        "message": "Order request placed. The restaurant will confirm it.",
    }


def create_booking_request(
    restaurant_id: str,
    customer: dict[str, Any],
    booking_date_text: str,
    booking_time_text: str,
    guests: int,
    note: str = "",
    data: dict[str, Any] | None = None,
    bookings_path: Path = BOOKINGS_FILE,
) -> dict[str, Any]:
    restaurant = _restaurant_or_404(restaurant_id, data)
    name = _clean_text(customer.get("name", ""))
    phone = str(customer.get("phone", "")).strip()
    if not name or not phone:
        raise ApiError("Please add your name and phone/WhatsApp.")
    if len(name) > 100 or len(str(note or "")) > 500:
        raise ApiError("Name or note is too long.")
    if not _valid_phone(phone):
        raise ApiError("Please enter a valid phone/WhatsApp number.")
    try:
        booking_date = date.fromisoformat(str(booking_date_text))
    except ValueError:
        raise ApiError("Please choose a valid booking date.") from None
    booking_time = None
    for fmt in ("%H:%M", "%I:%M %p"):
        try:
            booking_time = datetime.strptime(str(booking_time_text).strip(), fmt).time()
            break
        except ValueError:
            continue
    if booking_time is None:
        raise ApiError("Please choose a valid booking time.")
    if isinstance(guests, bool):
        raise ApiError("Please enter the number of guests.")
    try:
        guests = int(guests)
    except (TypeError, ValueError):
        raise ApiError("Please enter the number of guests.") from None

    if not restaurant.get("profile", {}).get("table_booking"):
        raise ApiError("Table booking is not available for this restaurant yet.")
    errors = validate_booking(
        restaurant.get("profile", {}), booking_date, booking_time, guests
    )
    if errors:
        raise ApiError(" ".join(errors))

    try:
        booking = create_booking(
            restaurant_id,
            restaurant.get("profile", {}).get("name", restaurant_id),
            {"name": name, "phone": phone, "source": "website-widget", "idempotency_key": str(customer.get("idempotency_key", "")).strip()[:100]},
            booking_date.isoformat(),
            booking_time.strftime("%I:%M %p"),
            guests,
            _clean_text(note),
            path=bookings_path,
        )
    except ValueError as error:
        raise ApiError(str(error), 409) from None
    if data is None:
        tenant_db.bump_usage(restaurant_id, "booking")
    return {
        "booking_id": booking["id"],
        "status": booking["status"],
        "date": booking["date"],
        "time": booking["time"],
        "guests": booking["guests"],
        "message": "Table booking request sent. The restaurant will confirm it.",
    }
