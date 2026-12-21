"""Storage for Restaurant AI.

Update 1 uses one JSON file so the project stays simple and free to run.
The rest of the app only talks to the functions in this file, so later we can
replace JSON with a real database (for many restaurants/admins) without
rewriting the chat screen or the future website widget.
"""

from __future__ import annotations

import copy
import os
import secrets
import json
import re
from pathlib import Path
from typing import Any

from restaurant_ai.demo_menu import build_demo_menu

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_FILE = BASE_DIR / "data" / "restaurants.json"

# Punjabi Tadka is now only the demo restaurant. Any restaurant/cafe can be
# added in the same format from the Admin Panel.
DEFAULT_DATA: dict[str, Any] = {
    "restaurants": [
        {
            "id": "punjabi-tadka",
            "profile": {
                "name": "Punjabi Tadka",
                "tagline": "Authentic Punjabi Taste",
                "type": "Pure Veg Restaurant",
                "description": (
                    "Punjabi Tadka is a famous pure veg Punjabi restaurant "
                    "located in Raja Park, Jaipur."
                ),
                "opening_time": "11:00 AM",
                "closing_time": "11:00 PM",
                "address": "Near Panchwati Circle, Raja Park, Jaipur, Rajasthan 302004",
                "location_url": "https://maps.app.goo.gl/sMoTPZrfR6HPKgDCA",
                "phone": "",  # Real number to be added by admin; do not publish a dummy number.
                "email": "",
                "rating": "4.8",
                "seating_capacity": 40,
                "parking": True,
                "parking_details": "Parking is available.",
                "home_delivery": True,
                "table_booking": True,
                "booking_details": "You can request a table from the Book Table tab with your name, phone, date, time, and number of guests. The restaurant will confirm it.",
                "timezone": "Asia/Kolkata",
            },
            "menu": build_demo_menu(),
            "faqs": [
                {
                    "question": "Is parking available?",
                    "answer": "Yes, parking is available.",
                    "keywords": "parking, car, bike, vehicle",
                },
                {
                    "question": "Do you offer home delivery?",
                    "answer": "Yes, home delivery is available. You can add dishes from the Menu tab and place an order request from the Order tab.",
                    "keywords": "delivery, home delivery",
                },
                {
                    "question": "How can I book a table?",
                    "answer": "You can request a table from the Book Table tab with your name, phone, date, time, and number of guests. The restaurant will confirm it.",
                    "keywords": "book, booking, table, reservation, reserve",
                },
            ],
        }
    ]
}


def slugify(text: str) -> str:
    """Make a simple, URL-friendly restaurant id, e.g. 'My Cafe' -> 'my-cafe'."""

    slug = re.sub(r"[^a-z0-9]+", "-", text.strip().lower()).strip("-")
    return (slug or "restaurant")[:48].strip("-") or "restaurant"


def load_data(path: Path = DATA_FILE) -> dict[str, Any]:
    """Load all restaurants. If the file is missing, return the demo data."""

    if not path.exists():
        return copy.deepcopy(DEFAULT_DATA)
    with path.open("r", encoding="utf-8") as file:
        data = json.load(file)
    if not isinstance(data, dict) or not isinstance(data.get("restaurants"), list) or not data["restaurants"]:
        raise ValueError("data/restaurants.json must contain a non-empty 'restaurants' list.")
    ids = set()
    for restaurant in data["restaurants"]:
        if not isinstance(restaurant, dict) or not restaurant.get("id"):
            raise ValueError("Every restaurant must have an id.")
        if restaurant["id"] in ids:
            raise ValueError(f"Duplicate restaurant id: {restaurant['id']}")
        ids.add(restaurant["id"])
        if not isinstance(restaurant.get("profile", {}), dict) or not isinstance(restaurant.get("menu", []), list) or not isinstance(restaurant.get("faqs", []), list):
            raise ValueError(f"Restaurant {restaurant['id']} has invalid profile/menu/faqs data.")
    return data


def save_data(data: dict[str, Any], path: Path = DATA_FILE) -> None:
    """Save all restaurants back to the JSON file."""

    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + "." + secrets.token_hex(6) + ".tmp")
    with tmp.open("w", encoding="utf-8") as file:
        json.dump(data, file, indent=2, ensure_ascii=False, allow_nan=False)
        file.write("\n")
        file.flush()
        os.fsync(file.fileno())
    tmp.replace(path)


def get_restaurant(data: dict[str, Any], restaurant_id: str) -> dict[str, Any] | None:
    for restaurant in data.get("restaurants", []):
        if restaurant.get("id") == restaurant_id:
            return restaurant
    return None


def unique_restaurant_id(data: dict[str, Any], name: str) -> str:
    existing = {restaurant.get("id") for restaurant in data.get("restaurants", [])}
    base = slugify(name)
    candidate = base
    number = 2
    while candidate in existing:
        candidate = f"{base}-{number}"
        number += 1
    return candidate


def new_restaurant(data: dict[str, Any], name: str) -> dict[str, Any]:
    """Create a blank restaurant/cafe that an admin can fill in."""

    return {
        "id": unique_restaurant_id(data, name),
        "profile": {
            "name": name.strip(),
            "tagline": "",
            "type": "Restaurant",
            "description": "",
            "opening_time": "11:00 AM",
            "closing_time": "11:00 PM",
            "address": "",
            "location_url": "",
            "phone": "",
            "email": "",
            "rating": "",
            "seating_capacity": 0,
            "parking": False,
            "parking_details": "",
            "home_delivery": False,
            "table_booking": False,
            "booking_details": "",
            "timezone": "",
        },
        "menu": [],
        "faqs": [],
    }
