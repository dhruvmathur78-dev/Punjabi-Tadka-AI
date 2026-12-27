"""Restaurant AI backend API (Update 4).

Run locally:
    pip install -r requirements-api.txt
    uvicorn api:app --reload --port 8000

Then open http://localhost:8000/demo for the website-widget demo page.
API docs (/docs) are disabled unless ENABLE_API_DOCS=1 (local dev only).

API keys (Groq/Gemini) are read from environment variables only and are
never sent to the website widget/browser.
"""

from __future__ import annotations

import os
import time
import uuid
from collections import defaultdict, deque
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from fastapi.exceptions import RequestValidationError
from pydantic import BaseModel, ConfigDict, Field

from restaurant_ai.api_security import docs_enabled, parse_allowed_origins, security_headers
from restaurant_ai.security_log import log_security_event
from restaurant_ai.api_service import (
    ApiError,
    chat,
    create_booking_request,
    create_order_request,
    public_restaurant,
)

BASE_DIR = Path(__file__).resolve().parent

def _load_dotenv() -> None:
    env_file = BASE_DIR / ".env"
    if not env_file.exists():
        return
    for line in env_file.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))

_load_dotenv()
WIDGET_FILE = BASE_DIR / "widget" / "restaurant-ai-widget.js"
DEMO_FILE = BASE_DIR / "examples" / "embed-demo.html"

DOCS_ENABLED = docs_enabled()
app = FastAPI(
    title="Restaurant AI API",
    description="Public chat, menu, order-request and table-booking API for any restaurant/cafe website.",
    version="0.7.0",
    # Docs expose the full API map: local development only (ENABLE_API_DOCS=1).
    docs_url="/docs" if DOCS_ENABLED else None,
    redoc_url="/redoc" if DOCS_ENABLED else None,
    openapi_url="/openapi.json" if DOCS_ENABLED else None,
)

# CORS: never "*" by default. Defaults = Dhruv's live website + local dev.
# Each new restaurant website origin must be added via ALLOWED_ORIGINS.
allowed_origins = parse_allowed_origins()
app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
)

# Simple in-memory rate limit for public endpoints. A production deployment
# should also use hosting-level rate limits / a shared store.
_request_times: dict[str, deque[float]] = defaultdict(deque)


def rate_limit(request: Request, limit: int = 60, window_seconds: int = 60) -> None:
    forwarded = request.headers.get("x-forwarded-for", "").split(",")[0].strip()
    client = forwarded or (request.client.host if request.client else "unknown")
    parts = [part for part in request.url.path.split("/") if part]
    route = "/".join(parts[:2] + parts[3:]) if len(parts) > 2 and parts[:2] == ["api", "restaurants"] else request.url.path
    bucket = f"{client}:{request.method}:{route}"
    now = time.monotonic()
    if len(_request_times) > 5000:
        for key in [k for k, v in _request_times.items() if not v or now - v[-1] > window_seconds]:
            del _request_times[key]
    times = _request_times[bucket]
    while times and now - times[0] > window_seconds:
        times.popleft()
    if len(times) >= limit:
        log_security_event("rate_limit_exceeded", route=route, limit=limit)
        raise HTTPException(
            status_code=429,
            detail="Too many requests. Please wait a minute and try again.",
        )
    times.append(now)


class HistoryItem(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")
    role: str = Field(max_length=20)
    content: str = Field(max_length=4000)


class ChatRequest(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")
    question: str = Field(min_length=1, max_length=1000)
    history: list[HistoryItem] = Field(default_factory=list, max_length=6)


class OrderItem(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")
    name: str = Field(min_length=1, max_length=200)
    variant: str = Field(default="Regular", max_length=50)
    category: str = Field(default="", max_length=100)
    quantity: int = Field(default=1, ge=1, le=50)


class Customer(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")
    name: str = Field(min_length=1, max_length=100)
    phone: str = Field(min_length=5, max_length=30)
    order_type: str = Field(default="Pickup", max_length=50)
    address: str = Field(default="", max_length=500)
    note: str = Field(default="", max_length=500)
    idempotency_key: str = Field(default="", max_length=100)


class OrderRequest(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")
    customer: Customer
    items: list[OrderItem] = Field(min_length=1, max_length=50)


class BookingRequest(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")
    customer: Customer
    date: str = Field(min_length=10, max_length=10)
    time: str = Field(min_length=4, max_length=10)
    guests: int = Field(ge=1, le=100)
    note: str = Field(default="", max_length=500)


def _call(function, *args, **kwargs):
    try:
        return function(*args, **kwargs)
    except ApiError as error:
        raise HTTPException(status_code=error.status_code, detail=str(error)) from None


@app.get("/")
@app.get("/health")
@app.head("/health")
def health() -> dict[str, Any]:
    return {
        "service": "Restaurant AI API",
        "status": "ok",
        "docs": "/docs" if DOCS_ENABLED else "disabled",
        "demo": "/demo",
        "widget": "/widget.js",
    }


@app.get("/api/restaurants/{restaurant_id}")
def get_restaurant(restaurant_id: str, request: Request) -> dict[str, Any]:
    rate_limit(request)
    return _call(public_restaurant, restaurant_id)


@app.post("/api/restaurants/{restaurant_id}/chat")
def post_chat(restaurant_id: str, payload: ChatRequest, request: Request) -> dict[str, Any]:
    rate_limit(request, limit=30)
    return _call(chat, restaurant_id, payload.question, [item.model_dump() for item in payload.history])


@app.post("/api/restaurants/{restaurant_id}/orders")
def post_order(restaurant_id: str, payload: OrderRequest, request: Request) -> dict[str, Any]:
    rate_limit(request, limit=20)
    result = _call(
        create_order_request,
        restaurant_id,
        payload.customer.model_dump(),
        [item.model_dump() for item in payload.items],
    )
    log_security_event("order_created", order_id=result.get("order_id") or result.get("id"),
                       restaurant_id=restaurant_id)
    return result


@app.post("/api/restaurants/{restaurant_id}/bookings")
def post_booking(restaurant_id: str, payload: BookingRequest, request: Request) -> dict[str, Any]:
    rate_limit(request, limit=20)
    result = _call(
        create_booking_request,
        restaurant_id,
        payload.customer.model_dump(),
        payload.date,
        payload.time,
        payload.guests,
        payload.note,
    )
    log_security_event("booking_created", booking_id=result.get("booking_id") or result.get("id"),
                       restaurant_id=restaurant_id)
    return result


@app.get("/widget.js")
def widget_js() -> FileResponse:
    return FileResponse(
        WIDGET_FILE,
        media_type="application/javascript",
        headers={"Cache-Control": "no-store, max-age=0"},
    )


@app.get("/demo", response_class=HTMLResponse)
def demo_page() -> HTMLResponse:
    return HTMLResponse(DEMO_FILE.read_text(encoding="utf-8"))


@app.exception_handler(RequestValidationError)
async def validation_error_handler(request: Request, exc: RequestValidationError):
    errors = [
        {"type": error.get("type"), "loc": error.get("loc"), "msg": error.get("msg")}
        for error in exc.errors()
    ]
    return JSONResponse({"detail": errors}, status_code=422)


@app.middleware("http")
async def security_and_size_guard(request: Request, call_next):
    request_id = uuid.uuid4().hex[:16]
    origin = request.headers.get("origin", "").rstrip("/")
    if origin and origin not in allowed_origins and request.url.path.startswith("/api/"):
        log_security_event("cors_origin_rejected", path=request.url.path, request_id=request_id)
    body = await request.body()
    if len(body) > 65_536:
        response = JSONResponse({"detail": "Request body too large."}, status_code=413)
    else:
        response = await call_next(request)
    for name, value in security_headers(
        request.url.path, is_https=request.url.scheme == "https"
    ).items():
        response.headers.setdefault(name, value)
    response.headers.setdefault("X-Request-ID", request_id)
    return response
