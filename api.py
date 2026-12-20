"""Restaurant AI backend API (Update 4).

Run locally:
    pip install -r requirements-api.txt
    uvicorn api:app --reload --port 8000

Then open http://localhost:8000/docs for API documentation and
http://localhost:8000/demo for the website-widget demo page.

API keys (Groq/Gemini) are read from environment variables only and are
never sent to the website widget/browser.
"""

from __future__ import annotations

import os
import time
from collections import defaultdict, deque
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse
from pydantic import BaseModel, Field

from restaurant_ai.api_service import (
    ApiError,
    chat,
    create_booking_request,
    create_order_request,
    public_restaurant,
)

BASE_DIR = Path(__file__).resolve().parent
WIDGET_FILE = BASE_DIR / "widget" / "restaurant-ai-widget.js"
DEMO_FILE = BASE_DIR / "examples" / "embed-demo.html"

app = FastAPI(
    title="Restaurant AI API",
    description="Public chat, menu, order-request and table-booking API for any restaurant/cafe website.",
    version="0.5.0",
)

# The widget must work on restaurant websites with other domains. For a real
# production launch, restrict this to known restaurant website domains.
allowed_origins = [
    origin.strip()
    for origin in os.getenv("ALLOWED_ORIGINS", "*").split(",")
    if origin.strip()
]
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
    client = request.client.host if request.client else "unknown"
    now = time.monotonic()
    times = _request_times[client]
    while times and now - times[0] > window_seconds:
        times.popleft()
    if len(times) >= limit:
        raise HTTPException(
            status_code=429,
            detail="Too many requests. Please wait a minute and try again.",
        )
    times.append(now)


class ChatRequest(BaseModel):
    question: str = Field(min_length=1, max_length=1000)
    history: list[dict[str, Any]] = Field(default_factory=list, max_length=6)


class OrderItem(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    variant: str = Field(default="Regular", max_length=50)
    quantity: int = Field(default=1, ge=1, le=50)


class Customer(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    phone: str = Field(min_length=5, max_length=30)
    order_type: str = Field(default="Pickup", max_length=50)
    address: str = Field(default="", max_length=500)
    note: str = Field(default="", max_length=500)


class OrderRequest(BaseModel):
    customer: Customer
    items: list[OrderItem] = Field(min_length=1, max_length=50)


class BookingRequest(BaseModel):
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
def health() -> dict[str, Any]:
    return {
        "service": "Restaurant AI API",
        "status": "ok",
        "docs": "/docs",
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
    return _call(chat, restaurant_id, payload.question, payload.history)


@app.post("/api/restaurants/{restaurant_id}/orders")
def post_order(restaurant_id: str, payload: OrderRequest, request: Request) -> dict[str, Any]:
    rate_limit(request, limit=20)
    return _call(
        create_order_request,
        restaurant_id,
        payload.customer.model_dump(),
        [item.model_dump() for item in payload.items],
    )


@app.post("/api/restaurants/{restaurant_id}/bookings")
def post_booking(restaurant_id: str, payload: BookingRequest, request: Request) -> dict[str, Any]:
    rate_limit(request, limit=20)
    return _call(
        create_booking_request,
        restaurant_id,
        payload.customer.model_dump(),
        payload.date,
        payload.time,
        payload.guests,
        payload.note,
    )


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
