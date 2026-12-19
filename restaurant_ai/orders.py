"""Order cart and table-booking logic for Restaurant AI (Update 3).

Pure functions only: no Streamlit here, so the same logic can later power the
website widget/backend API in Update 4.
"""

from __future__ import annotations

import re
from datetime import date, time
from typing import Any

ORDER_STATUSES = ["New", "Confirmed", "Preparing", "Ready", "Completed", "Cancelled"]
BOOKING_STATUSES = ["New", "Confirmed", "Completed", "Cancelled"]


def dish_variants(item: dict[str, Any]) -> list[tuple[str, float]]:
    """Return orderable (variant, price) pairs. MRP/unpriced dishes return []."""

    half = float(item.get("price_half") or 0)
    full = float(item.get("price_full") or 0)
    price = float(item.get("price") or 0)
    if half > 0 and full > 0:
        return [("Half", half), ("Full", full)]
    if full > 0 and price > 0 and full != price:
        return [("Half", price), ("Full", full)]
    if price > 0:
        return [("Regular", price)]
    if half > 0:
        return [("Half", half)]
    if full > 0:
        return [("Full", full)]
    return []


def cart_key(name: str, variant: str) -> str:
    return f"{name.strip().lower()}|{variant.strip().lower()}"


def add_to_cart(
    cart: dict[str, dict[str, Any]],
    item: dict[str, Any],
    variant: str = "Regular",
    quantity: int = 1,
) -> dict[str, Any]:
    """Add a dish to cart dict. Raises ValueError for unpriced/MRP dishes."""

    variants = dict(dish_variants(item))
    if not variants:
        raise ValueError(
            f"{item.get('name', 'This dish')} has no fixed price in the menu "
            "(MRP / price not added), so it cannot be added to the cart yet."
        )
    if variant not in variants:
        variant = next(iter(variants))
    quantity = max(1, int(quantity))
    key = cart_key(str(item.get("name", "")), variant)
    if key in cart:
        cart[key]["quantity"] += quantity
    else:
        cart[key] = {
            "name": item.get("name", ""),
            "category": item.get("category", ""),
            "variant": variant,
            "unit_price": variants[variant],
            "quantity": quantity,
        }
    return cart[key]


def set_cart_quantity(cart: dict[str, dict[str, Any]], key: str, quantity: int) -> None:
    if quantity <= 0:
        cart.pop(key, None)
    elif key in cart:
        cart[key]["quantity"] = int(quantity)


def cart_items(cart: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
    items = []
    for key, item in cart.items():
        line = dict(item)
        line["key"] = key
        line["line_total"] = round(float(item["unit_price"]) * int(item["quantity"]), 2)
        items.append(line)
    return items


def cart_total(cart: dict[str, dict[str, Any]]) -> float:
    return round(sum(item["line_total"] for item in cart_items(cart)), 2)


def cart_count(cart: dict[str, dict[str, Any]]) -> int:
    return sum(int(item.get("quantity", 0)) for item in cart.values())


def format_money(amount: float) -> str:
    return f"₹{amount:,.0f}" if float(amount).is_integer() else f"₹{amount:,.2f}"


_WORD_NUMBERS = {
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5,
    "ek": 1, "do": 2, "teen": 3, "char": 4, "paanch": 5, "panch": 5,
}


def parse_add_request(
    question: str, menu: list[dict[str, Any]]
) -> tuple[dict[str, Any], str, int] | None:
    """Detect chat requests like 'add 2 Chur Chur Naan to cart'.

    Returns (menu_item, variant, quantity) or None. Only exact/longest dish
    name matches are used, so normal menu questions are not treated as orders.
    """

    text = " ".join(question.strip().lower().split())
    if not any(
        word in text
        for word in ("add", "cart", "order karo", "order kar", "chahiye order", "mangwa")
    ):
        return None
    if "add" not in text and "cart" not in text and "order" not in text and "mangwa" not in text:
        return None

    quantity = 1
    number_match = re.search(r"\b(\d{1,2})\b", text)
    if number_match:
        quantity = min(20, max(1, int(number_match.group(1))))
    else:
        for word, value in _WORD_NUMBERS.items():
            if re.search(rf"\b{word}\b", text):
                quantity = value
                break

    variant = "Regular"
    if re.search(r"\bfull\b", text):
        variant = "Full"
    elif re.search(r"\bhalf\b", text):
        variant = "Half"

    matches = [
        item
        for item in menu
        if item.get("available", True)
        and str(item.get("name", "")).lower() in text
    ]
    if not matches:
        return None
    item = max(matches, key=lambda dish: len(str(dish.get("name", ""))))
    if variant == "Regular" and dish_variants(item):
        variant = dish_variants(item)[0][0]
    return item, variant, quantity


def _parse_clock(value: str) -> time | None:
    text = str(value or "").strip().upper()
    for fmt in ("%I:%M %p", "%I %p", "%H:%M"):
        try:
            from datetime import datetime

            return datetime.strptime(text, fmt).time()
        except ValueError:
            continue
    return None


def validate_booking(
    profile: dict[str, Any],
    booking_date: date,
    booking_time: time,
    guests: int,
    today: date | None = None,
) -> list[str]:
    """Return booking validation errors (empty list means valid)."""

    errors: list[str] = []
    today = today or date.today()
    if booking_date < today:
        errors.append("Please choose today or a future date.")
    if guests < 1:
        errors.append("Guests must be at least 1.")
    capacity = int(profile.get("seating_capacity") or 0)
    if capacity and guests > capacity:
        errors.append(
            f"This restaurant's seating capacity is {capacity}. "
            "For a bigger group, please contact the restaurant directly."
        )
    opening = _parse_clock(str(profile.get("opening_time", "")))
    closing = _parse_clock(str(profile.get("closing_time", "")))
    if opening and closing and opening < closing:
        if not (opening <= booking_time <= closing):
            errors.append(
                f"Please choose a time between {profile.get('opening_time')} "
                f"and {profile.get('closing_time')}."
            )
    return errors
