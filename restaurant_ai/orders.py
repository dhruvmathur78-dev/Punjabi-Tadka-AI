"""Order cart and table-booking logic for Restaurant AI (Update 3).

Pure functions only: no Streamlit here, so the same logic can later power the
website widget/backend API in Update 4.
"""

from __future__ import annotations

import math
import re
from datetime import date, time
from typing import Any

ORDER_STATUSES = ["New", "Confirmed", "Preparing", "Ready", "Completed", "Cancelled"]
BOOKING_STATUSES = ["New", "Confirmed", "Completed", "Cancelled"]


def dish_variants(item: dict[str, Any]) -> list[tuple[str, float]]:
    """Return orderable (variant, price) pairs. MRP/unpriced dishes return []."""

    def _num(value: Any) -> float:
        if isinstance(value, bool):
            return 0.0
        try:
            number = float(value or 0)
        except (TypeError, ValueError):
            return 0.0
        return max(0.0, number) if math.isfinite(number) else 0.0

    half = _num(item.get("price_half"))
    full = _num(item.get("price_full"))
    price = _num(item.get("price"))
    if half > 0 and full > 0:
        return [("Half", half), ("Full", full)] if half <= full else []
    if full > 0 and price > 0 and full != price:
        return [("Half", price), ("Full", full)]
    if price > 0:
        return [("Regular", price)]
    if half > 0:
        return [("Half", half)]
    if full > 0:
        return [("Full", full)]
    return []


def cart_key(name: str, variant: str, category: str = "") -> str:
    return f"{category.strip().lower()}|{name.strip().lower()}|{variant.strip().lower()}"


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
    canonical = {name.lower(): name for name in variants}
    if str(variant).strip().lower() not in canonical:
        raise ValueError(
            f"{item.get('name', 'This dish')} is not available in variant "
            f"'{variant}'. Available: {', '.join(variants)}."
        )
    variant = canonical[str(variant).strip().lower()]
    if isinstance(quantity, bool):
        raise ValueError("Invalid quantity.")
    quantity = max(1, int(quantity))
    key = cart_key(str(item.get("name", "")), variant, str(item.get("category", "")))
    if key in cart:
        if cart[key]["quantity"] + quantity > 50:
            raise ValueError("Quantity for one dish cannot exceed 50 in one order request.")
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
        cart[key]["quantity"] = min(50, int(quantity))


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
    "ek": 1, "teen": 3, "paanch": 5, "panch": 5,
}


def parse_add_request(
    question: str, menu: list[dict[str, Any]]
) -> tuple[dict[str, Any], str, int] | None:
    """Detect chat requests like 'add 2 Chur Chur Naan to cart'.

    Returns (menu_item, variant, quantity) or None. Only exact/longest dish
    name matches are used, so normal menu questions are not treated as orders.
    """

    text = " ".join(question.strip().lower().split())
    if re.search(r"\b(don't|do not|never|mat)\b.*\b(add|order)\b", text):
        return None
    if not any(
        word in text
        for word in ("add", "cart", "order karo", "order kar", "chahiye order", "mangwa")
    ):
        return None
    if "add" not in text and "cart" not in text and "order" not in text and "mangwa" not in text:
        return None

    quantity = 1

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
    quantity_text = text.replace(str(item.get("name", "")).lower(), " ")
    quantity_text = re.sub(r"\b(?:table|seat)\s*\d+\b", " ", quantity_text)
    number_match = re.search(r"\b(\d{1,3})\b", quantity_text)
    if number_match:
        if int(number_match.group(1)) == 0 or int(number_match.group(1)) > 50:
            return None
        quantity = int(number_match.group(1))
    else:
        for word, value in _WORD_NUMBERS.items():
            if re.search(rf"\b{word}\b", quantity_text):
                quantity = value
                break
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
    now: Any = None,
) -> list[str]:
    """Return booking validation errors (empty list means valid)."""

    errors: list[str] = []
    if now is None and profile.get("timezone"):
        try:
            from datetime import datetime
            from zoneinfo import ZoneInfo
            now = datetime.now(ZoneInfo(str(profile["timezone"])))
        except Exception:
            now = None
    today = today or (now.date() if now else date.today())
    if now and booking_date == today:
        from datetime import datetime, timedelta
        if datetime.combine(booking_date, booking_time, tzinfo=now.tzinfo) <= now + timedelta(minutes=30):
            errors.append("Please choose a booking time at least 30 minutes from now.")
    if booking_date < today:
        errors.append("Please choose today or a future date.")
    from datetime import timedelta

    if booking_date > today + timedelta(days=90):
        errors.append("Please choose a date within the next 90 days.")
    if guests < 1:
        errors.append("Guests must be at least 1.")
    try:
        capacity = int(profile.get("seating_capacity") or 0)
    except (TypeError, ValueError):
        capacity = 0
    if capacity and guests > capacity:
        errors.append(
            f"This restaurant's seating capacity is {capacity}. "
            "For a bigger group, please contact the restaurant directly."
        )
    opening = _parse_clock(str(profile.get("opening_time", "")))
    closing = _parse_clock(str(profile.get("closing_time", "")))
    if opening and closing:
        inside = (
            opening <= booking_time <= closing
            if opening < closing
            else booking_time >= opening or booking_time <= closing
        )
        if not inside:
            errors.append(
                f"Please choose a time between {profile.get('opening_time')} "
                f"and {profile.get('closing_time')}."
            )
    return errors
