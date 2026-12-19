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
from restaurant_ai.records import BOOKINGS_FILE, ORDERS_FILE, create_booking, create_order
from restaurant_ai.storage import get_restaurant, load_data


class ApiError(ValueError):
    """Validation error with an HTTP-friendly status code."""

    def __init__(self, message: str, status_code: int = 400):
        super().__init__(message)
        self.status_code = status_code


def _restaurant_or_404(restaurant_id: str, data: dict[str, Any] | None = None) -> dict[str, Any]:
    restaurant = get_restaurant(data or load_data(), restaurant_id)
    if not restaurant:
        raise ApiError("Restaurant not found. Please check the restaurant ID.", 404)
    return restaurant


def public_restaurant(
    restaurant_id: str, data: dict[str, Any] | None = None
) -> dict[str, Any]:
    restaurant = _restaurant_or_404(restaurant_id, data)
    menu = []
    for item in restaurant.get("menu", []):
        if not item.get("available", True):
            continue
        public_item = dict(item)
        public_item["variants"] = [
            {"name": name, "price": price} for name, price in dish_variants(item)
        ]
        menu.append(public_item)
    return {
        "id": restaurant.get("id"),
        "profile": restaurant.get("profile", {}),
        "menu": menu,
        "faqs": restaurant.get("faqs", []),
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
    return {
        "restaurant_id": restaurant_id,
        "answer": answer_question(
            restaurant,
            question,
            history=safe_history,
            llm_config=_llm_config_from_env(),
        ),
    }


def create_order_request(
    restaurant_id: str,
    customer: dict[str, Any],
    requested_items: list[dict[str, Any]],
    data: dict[str, Any] | None = None,
    orders_path: Path = ORDERS_FILE,
) -> dict[str, Any]:
    restaurant = _restaurant_or_404(restaurant_id, data)
    name = str(customer.get("name", "")).strip()
    phone = str(customer.get("phone", "")).strip()
    order_type = str(customer.get("order_type", "Pickup")).strip() or "Pickup"
    address = str(customer.get("address", "")).strip()
    note = str(customer.get("note", "")).strip()
    if not name or not phone:
        raise ApiError("Please add your name and phone/WhatsApp.")
    if order_type == "Home delivery" and not address:
        raise ApiError("Please add the delivery address.")
    if not requested_items:
        raise ApiError("Your cart is empty.")
    if len(requested_items) > 50:
        raise ApiError("Too many items in one order request.")

    menu_by_name = {
        str(item.get("name", "")).strip().lower(): item
        for item in restaurant.get("menu", [])
        if item.get("available", True)
    }
    cart: dict[str, dict[str, Any]] = {}
    for requested in requested_items:
        dish_name = str(requested.get("name", "")).strip()
        item = menu_by_name.get(dish_name.lower())
        if not item:
            raise ApiError(f"Dish not found in this restaurant's menu: {dish_name}")
        variant = str(requested.get("variant", "Regular")).strip() or "Regular"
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
        },
        cart_items(cart),
        cart_total(cart),
        path=orders_path,
    )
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
    name = str(customer.get("name", "")).strip()
    phone = str(customer.get("phone", "")).strip()
    if not name or not phone:
        raise ApiError("Please add your name and phone/WhatsApp.")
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
    try:
        guests = int(guests)
    except (TypeError, ValueError):
        raise ApiError("Please enter the number of guests.") from None

    errors = validate_booking(
        restaurant.get("profile", {}), booking_date, booking_time, guests
    )
    if errors:
        raise ApiError(" ".join(errors))

    booking = create_booking(
        restaurant_id,
        restaurant.get("profile", {}).get("name", restaurant_id),
        {"name": name, "phone": phone, "source": "website-widget"},
        booking_date.isoformat(),
        booking_time.strftime("%I:%M %p"),
        guests,
        str(note or "").strip(),
        path=bookings_path,
    )
    return {
        "booking_id": booking["id"],
        "status": booking["status"],
        "date": booking["date"],
        "time": booking["time"],
        "guests": booking["guests"],
        "message": "Table booking request sent. The restaurant will confirm it.",
    }
