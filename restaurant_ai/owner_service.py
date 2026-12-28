"""Update 7 owner-panel logic (framework-free, tenant-isolated).

Every function takes the authenticated owner dict and only ever touches
that owner's own restaurant. Super-admin functions check the role here too,
so a route mistake cannot leak another tenant's data.
"""

from __future__ import annotations

import re
import secrets
from pathlib import Path
from typing import Any, Callable
from urllib.parse import urlparse

from restaurant_ai import db
from restaurant_ai.llm import LLMConfig, ask_llm
from restaurant_ai.records import list_bookings, list_orders

PROFILE_FIELDS = {
    "name": 100, "tagline": 150, "type": 80, "description": 1000,
    "opening_time": 20, "closing_time": 20, "address": 300,
    "location_url": 500, "phone": 30, "email": 254, "rating": 10,
    "parking_details": 300, "booking_details": 500, "timezone": 60,
}
PROFILE_BOOLS = ("parking", "home_delivery", "table_booking")
MAX_MENU_ITEMS = 500
MAX_FAQS = 100
MAX_DOMAINS = 5


class OwnerError(ValueError):
    def __init__(self, message: str, status_code: int = 400):
        super().__init__(message)
        self.status_code = status_code


def _own_restaurant(owner: dict[str, Any], path: Path | None = None) -> dict[str, Any]:
    if owner.get("role") != db.OWNER or not owner.get("restaurant_id"):
        raise OwnerError("Please log in with your restaurant account.", 403)
    restaurant = db.get_db_restaurant(owner["restaurant_id"], path)
    if not restaurant:
        raise OwnerError("Your restaurant was not found.", 404)
    return restaurant


def _clean(value: Any, limit: int) -> str:
    text = re.sub(r"[\x00-\x1f\x7f]", "", str(value or "")).strip()
    if len(text) > limit:
        raise OwnerError("One of the fields is too long.")
    return text


def _price(value: Any) -> float:
    if isinstance(value, bool):
        raise OwnerError("Price must be a number.")
    try:
        number = float(value or 0)
    except (TypeError, ValueError):
        raise OwnerError("Price must be a number.") from None
    if not (0 <= number <= 100000):
        raise OwnerError("Price looks wrong. Please check it.")
    return number


def normalize_domain(value: str) -> str:
    """'example.com' / 'https://www.example.com/page' -> 'https://www.example.com'."""
    raw = str(value or "").strip().lower().rstrip("/")
    if not raw or "*" in raw or " " in raw:
        raise OwnerError("Please enter a website domain like example.com (no *).")
    parsed = urlparse(raw if "://" in raw else f"https://{raw}")
    host = parsed.hostname or ""
    if parsed.scheme not in {"http", "https"} or "." not in host or host.startswith("."):
        raise OwnerError("Please enter a website domain like example.com.")
    if not re.fullmatch(r"[a-z0-9.-]+", host):
        raise OwnerError("Please enter a website domain like example.com.")
    port = f":{parsed.port}" if parsed.port else ""
    return f"{parsed.scheme}://{host}{port}"


def owner_view(owner: dict[str, Any], path: Path | None = None,
               api_base: str = "") -> dict[str, Any]:
    restaurant = _own_restaurant(owner, path)
    return {
        "restaurant_id": restaurant["id"],
        "enabled": restaurant["enabled"],
        "profile": restaurant["profile"],
        "menu": restaurant["menu"],
        "faqs": restaurant["faqs"],
        "domains": restaurant["domains"],
        "widget_color": restaurant["widget_color"],
        "api_key": db.api_key_status(restaurant["id"], path),
        "embed_code": embed_code(restaurant, api_base),
    }


def embed_code(restaurant: dict[str, Any], api_base: str = "") -> str:
    base = (api_base or "https://YOUR-API-DOMAIN").rstrip("/")
    color = restaurant.get("widget_color") or "#1B5E20"
    if not re.fullmatch(r"#[0-9a-fA-F]{6}", color):
        color = "#1B5E20"
    return (
        f'<script src="{base}/widget.js" '
        f'data-restaurant-id="{restaurant["id"]}" '
        f'data-api-url="{base}" data-color="{color}"></script>'
    )


def update_profile(owner: dict[str, Any], payload: dict[str, Any],
                   path: Path | None = None) -> dict[str, Any]:
    restaurant = _own_restaurant(owner, path)
    profile = dict(restaurant["profile"])
    for field, limit in PROFILE_FIELDS.items():
        if field in payload:
            profile[field] = _clean(payload[field], limit)
    if not profile.get("name"):
        raise OwnerError("Restaurant name cannot be empty.")
    for field in PROFILE_BOOLS:
        if field in payload:
            profile[field] = payload[field] is True
    if "seating_capacity" in payload:
        try:
            capacity = int(payload["seating_capacity"])
        except (TypeError, ValueError):
            raise OwnerError("Seating capacity must be a number.") from None
        if not (0 <= capacity <= 10000):
            raise OwnerError("Seating capacity looks wrong.")
        profile["seating_capacity"] = capacity
    if "widget_color" in payload:
        color = str(payload["widget_color"] or "").strip()
        if not re.fullmatch(r"#[0-9a-fA-F]{6}", color):
            raise OwnerError("Widget colour must look like #1B5E20.")
        restaurant["widget_color"] = color
    restaurant["profile"] = profile
    db.save_restaurant(restaurant, path)
    return owner_view(owner, path)


def _clean_menu_item(payload: dict[str, Any]) -> dict[str, Any]:
    name = _clean(payload.get("name"), 200)
    if not name:
        raise OwnerError("Dish name is required.")
    spice = _clean(payload.get("spice_level") or "Medium", 20)
    if spice not in {"Mild", "Medium", "Spicy"}:
        spice = "Medium"
    return {
        "id": _clean(payload.get("id"), 40) or secrets.token_hex(6),
        "name": name,
        "category": _clean(payload.get("category") or "Menu", 100),
        "price": _price(payload.get("price")),
        "price_half": _price(payload.get("price_half")),
        "price_full": _price(payload.get("price_full")),
        "veg": payload.get("veg") is not False,
        "spice_level": spice,
        "popular": payload.get("popular") is True,
        "available": payload.get("available") is not False,
        "description": _clean(payload.get("description"), 500),
        "image_url": _clean(payload.get("image_url"), 500),
    }


def upsert_menu_item(owner: dict[str, Any], payload: dict[str, Any],
                     path: Path | None = None) -> dict[str, Any]:
    restaurant = _own_restaurant(owner, path)
    item = _clean_menu_item(payload)
    menu = list(restaurant["menu"])
    for index, existing in enumerate(menu):
        if existing.get("id") and existing["id"] == item["id"]:
            menu[index] = item
            break
    else:
        if len(menu) >= MAX_MENU_ITEMS:
            raise OwnerError("Menu is full (500 dishes).")
        menu.append(item)
    restaurant["menu"] = menu
    db.save_restaurant(restaurant, path)
    return item


def delete_menu_item(owner: dict[str, Any], item_id: str,
                     path: Path | None = None) -> None:
    restaurant = _own_restaurant(owner, path)
    menu = [i for i in restaurant["menu"] if i.get("id") != item_id]
    if len(menu) == len(restaurant["menu"]):
        raise OwnerError("Dish not found.", 404)
    restaurant["menu"] = menu
    db.save_restaurant(restaurant, path)


def upsert_faq(owner: dict[str, Any], payload: dict[str, Any],
               path: Path | None = None) -> dict[str, Any]:
    restaurant = _own_restaurant(owner, path)
    question = _clean(payload.get("question"), 300)
    answer = _clean(payload.get("answer"), 1000)
    if not question or not answer:
        raise OwnerError("FAQ question and answer are both required.")
    faq = {
        "id": _clean(payload.get("id"), 40) or secrets.token_hex(6),
        "question": question, "answer": answer,
        "keywords": _clean(payload.get("keywords"), 300),
    }
    faqs = list(restaurant["faqs"])
    for index, existing in enumerate(faqs):
        if existing.get("id") and existing["id"] == faq["id"]:
            faqs[index] = faq
            break
    else:
        if len(faqs) >= MAX_FAQS:
            raise OwnerError("FAQ list is full (100).")
        faqs.append(faq)
    restaurant["faqs"] = faqs
    db.save_restaurant(restaurant, path)
    return faq


def delete_faq(owner: dict[str, Any], faq_id: str, path: Path | None = None) -> None:
    restaurant = _own_restaurant(owner, path)
    faqs = [f for f in restaurant["faqs"] if f.get("id") != faq_id]
    if len(faqs) == len(restaurant["faqs"]):
        raise OwnerError("FAQ not found.", 404)
    restaurant["faqs"] = faqs
    db.save_restaurant(restaurant, path)


def update_domains(owner: dict[str, Any], domains: list[Any],
                   path: Path | None = None) -> list[str]:
    restaurant = _own_restaurant(owner, path)
    if not isinstance(domains, list) or len(domains) > MAX_DOMAINS:
        raise OwnerError(f"Add at most {MAX_DOMAINS} website domains.")
    cleaned: list[str] = []
    for domain in domains:
        if str(domain or "").strip():
            origin = normalize_domain(str(domain))
            if origin not in cleaned:
                cleaned.append(origin)
    restaurant["domains"] = cleaned
    db.save_restaurant(restaurant, path)
    return cleaned


def save_own_api_key(owner: dict[str, Any], provider: str, api_key: str,
                     path: Path | None = None) -> dict[str, Any]:
    restaurant = _own_restaurant(owner, path)
    try:
        return db.set_api_key(restaurant["id"], provider, api_key, path)
    except ValueError as error:
        raise OwnerError(str(error)) from None


def remove_own_api_key(owner: dict[str, Any], path: Path | None = None) -> dict[str, Any]:
    restaurant = _own_restaurant(owner, path)
    db.delete_api_key(restaurant["id"], path)
    return db.api_key_status(restaurant["id"], path)


def test_own_api_key(owner: dict[str, Any], path: Path | None = None,
                     opener: Callable[..., Any] | None = None) -> dict[str, Any]:
    """One tiny provider call with the saved key; result only, never the key."""
    restaurant = _own_restaurant(owner, path)
    saved = db.decrypt_api_key(restaurant["id"], path)
    if not saved:
        raise OwnerError("First save your API key, then test it.")
    provider, key = saved
    config = LLMConfig(
        groq_api_key=key if provider == "groq" else "",
        gemini_api_key=key if provider == "gemini" else "",
        timeout_seconds=15,
    )
    answer = ask_llm(config, restaurant, "Reply with only: OK", opener=opener)
    return {
        "ok": bool(answer),
        "provider": provider,
        "message": ("Key kaam kar rahi hai. AI answers ON hain."
                    if answer else
                    "Key se jawab nahi aaya. Key/quota check karo; tab tak "
                    "menu/timing wale local answers chalte rahenge."),
    }


def own_records(owner: dict[str, Any]) -> dict[str, Any]:
    restaurant = _own_restaurant(owner)
    return {
        "orders": list_orders(restaurant["id"])[:50],
        "bookings": list_bookings(restaurant["id"])[:50],
    }


# ---------------------------------------------------------------- super admin

def _require_super(owner: dict[str, Any]) -> None:
    if owner.get("role") != db.SUPER_ADMIN:
        raise OwnerError("Only the main admin can do this.", 403)


def admin_list(owner: dict[str, Any], path: Path | None = None) -> list[dict[str, Any]]:
    _require_super(owner)
    return db.list_restaurants_admin(path)


def admin_set_enabled(owner: dict[str, Any], restaurant_id: str, enabled: bool,
                      path: Path | None = None) -> dict[str, Any]:
    _require_super(owner)
    if not db.set_restaurant_enabled(restaurant_id, enabled, path):
        raise OwnerError("Restaurant not found.", 404)
    return {"restaurant_id": restaurant_id, "enabled": enabled}
