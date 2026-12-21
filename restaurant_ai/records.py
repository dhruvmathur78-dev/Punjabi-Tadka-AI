"""Private order/booking records for Restaurant AI (Update 3).

Orders and bookings contain customer names, phone numbers and addresses, so
their JSON files are gitignored and must never be committed to GitHub.
Later this module can be replaced with a real database without changing the UI.
"""

from __future__ import annotations

import hashlib
import json
import os
import secrets
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

BASE_DIR = Path(__file__).resolve().parent.parent
ORDERS_FILE = BASE_DIR / "data" / "orders.json"
BOOKINGS_FILE = BASE_DIR / "data" / "bookings.json"
_LOCK = threading.Lock()


def _load(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError) as error:
        raise ValueError(f"Records file {path.name} is corrupt. Please repair it; it was not overwritten.") from error
    if not isinstance(data, list) or any(not isinstance(record, dict) for record in data):
        raise ValueError(f"Records file {path.name} has an invalid format. Please repair it; it was not overwritten.")
    return data


def _save(path: Path, records: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + "." + secrets.token_hex(6) + ".tmp")
    with tmp.open("w", encoding="utf-8") as file:
        file.write(json.dumps(records, indent=2, ensure_ascii=False))
        file.flush()
        os.fsync(file.fileno())
    try:
        os.chmod(tmp, 0o600)
    except OSError:
        pass
    tmp.replace(path)


def _new_id(prefix: str) -> str:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S")
    return f"{prefix}-{stamp}-{secrets.token_hex(4).upper()}"


def _create_order_locked(
    restaurant_id: str,
    restaurant_name: str,
    customer: dict[str, Any],
    items: list[dict[str, Any]],
    total: float,
    path: Path = ORDERS_FILE,
) -> dict[str, Any]:
    records = _load(path)
    idempotency_key = str(customer.get("idempotency_key", "")).strip()[:100]
    payload_hash = hashlib.sha256(json.dumps([restaurant_id, customer, items, total], sort_keys=True, default=str).encode()).hexdigest()
    if idempotency_key:
        for existing in records:
            if existing.get("restaurant_id") == restaurant_id and existing.get("idempotency_key") == idempotency_key:
                if existing.get("payload_hash") not in ("", payload_hash):
                    raise ValueError("This request key was already used for a different order. Please retry.")
                return existing
    customer = {k: v for k, v in customer.items() if k != "idempotency_key"}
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
        "idempotency_key": idempotency_key,
        "payload_hash": payload_hash,
    }
    records.append(order)
    _save(path, records)
    return order


def _create_booking_locked(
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
    idempotency_key = str(customer.get("idempotency_key", "")).strip()[:100]
    payload_hash = hashlib.sha256(json.dumps([restaurant_id, customer, booking_date, booking_time, guests, note], sort_keys=True, default=str).encode()).hexdigest()
    if idempotency_key:
        for existing in records:
            if existing.get("restaurant_id") == restaurant_id and existing.get("idempotency_key") == idempotency_key:
                if existing.get("payload_hash") not in ("", payload_hash):
                    raise ValueError("This request key was already used for a different booking. Please retry.")
                return existing
    customer = {k: v for k, v in customer.items() if k != "idempotency_key"}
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
        "idempotency_key": idempotency_key,
        "payload_hash": payload_hash,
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


def _update_status_locked(
    record_id: str, status: str, path: Path, restaurant_id: str | None = None
) -> dict[str, Any] | None:
    allowed = {"New", "Confirmed", "Preparing", "Ready", "Completed", "Cancelled"}
    if status not in allowed:
        raise ValueError("Invalid status.")
    records = _load(path)
    for record in records:
        if record.get("id") == record_id and (restaurant_id is None or record.get("restaurant_id") == restaurant_id):
            record["status"] = status
            _save(path, records)
            return record
    return None


def create_order(*args, **kwargs):
    with _LOCK:
        return _create_order_locked(*args, **kwargs)


def create_booking(*args, **kwargs):
    with _LOCK:
        return _create_booking_locked(*args, **kwargs)


def update_status(*args, **kwargs):
    with _LOCK:
        return _update_status_locked(*args, **kwargs)
