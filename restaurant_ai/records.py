"""Private order/booking records for Restaurant AI (Update 3).

Orders and bookings contain customer names, phone numbers and addresses, so
their JSON files are gitignored and must never be committed to GitHub.
Later this module can be replaced with a real database without changing the UI.
"""

from __future__ import annotations

import json
import secrets
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

BASE_DIR = Path(__file__).resolve().parent.parent
ORDERS_FILE = BASE_DIR / "data" / "orders.json"
BOOKINGS_FILE = BASE_DIR / "data" / "bookings.json"


def _load(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return []
    return data if isinstance(data, list) else []


def _save(path: Path, records: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(records, indent=2, ensure_ascii=False), encoding="utf-8"
    )


def _new_id(prefix: str) -> str:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S")
    return f"{prefix}-{stamp}-{secrets.token_hex(2).upper()}"


def create_order(
    restaurant_id: str,
    restaurant_name: str,
    customer: dict[str, Any],
    items: list[dict[str, Any]],
    total: float,
    path: Path = ORDERS_FILE,
) -> dict[str, Any]:
    records = _load(path)
    order = {
        "id": _new_id("ORD"),
        "restaurant_id": restaurant_id,
        "restaurant_name": restaurant_name,
        "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "status": "New",
        "customer": customer,
        "items": [
            {key: item[key] for key in ("name", "category", "variant", "unit_price", "quantity", "line_total")}
            for item in items
        ],
        "total": total,
    }
    records.append(order)
    _save(path, records)
    return order


def create_booking(
    restaurant_id: str,
    restaurant_name: str,
    customer: dict[str, Any],
    booking_date: str,
    booking_time: str,
    guests: int,
    note: str = "",
    path: Path = BOOKINGS_FILE,
) -> dict[str, Any]:
    records = _load(path)
    booking = {
        "id": _new_id("TBL"),
        "restaurant_id": restaurant_id,
        "restaurant_name": restaurant_name,
        "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "status": "New",
        "customer": customer,
        "date": booking_date,
        "time": booking_time,
        "guests": guests,
        "note": note,
    }
    records.append(booking)
    _save(path, records)
    return booking


def list_orders(restaurant_id: str, path: Path = ORDERS_FILE) -> list[dict[str, Any]]:
    return [
        record
        for record in reversed(_load(path))
        if record.get("restaurant_id") == restaurant_id
    ]


def list_bookings(restaurant_id: str, path: Path = BOOKINGS_FILE) -> list[dict[str, Any]]:
    return [
        record
        for record in reversed(_load(path))
        if record.get("restaurant_id") == restaurant_id
    ]


def update_status(
    record_id: str, status: str, path: Path
) -> dict[str, Any] | None:
    records = _load(path)
    for record in records:
        if record.get("id") == record_id:
            record["status"] = status
            _save(path, records)
            return record
    return None
