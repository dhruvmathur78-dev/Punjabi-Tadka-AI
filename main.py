"""Restaurant AI — standalone app (Updates 1-3).

One app, two sides:
- Customer side: chat, menu cards, order cart, and table booking.
- Admin side: the restaurant admin adds/edits profile, timings, menu table,
  popular dishes, and FAQs. The chatbot answers from that data only.

Punjabi Tadka is the demo restaurant. Any restaurant/cafe can be added.
"""

from __future__ import annotations

import copy
import hashlib
import html
import re
import secrets
import json
import math
import os
from datetime import date, time, timedelta

import pandas as pd
import streamlit as st

from restaurant_ai.auth import (
    MIN_PASSWORD_LENGTH,
    RESTAURANT_ADMIN,
    SUPER_ADMIN,
    authenticate,
    authenticate_detailed,
    begin_totp_enrollment,
    can_manage_restaurant,
    change_password,
    confirm_totp_enrollment,
    create_user,
    disable_totp,
    load_users,
    save_users,
)
from restaurant_ai.chat_engine import answer_question, format_price, response_protection_answer
from restaurant_ai.llm import DEFAULT_GEMINI_MODEL, DEFAULT_GROQ_MODEL, LLMConfig
from restaurant_ai.orders import (
    BOOKING_STATUSES,
    ORDER_STATUSES,
    add_to_cart,
    cart_count,
    cart_items,
    cart_total,
    dish_variants,
    format_money,
    parse_add_request,
    set_cart_quantity,
    validate_booking,
)
from restaurant_ai.records import (
    BOOKINGS_FILE,
    ORDERS_FILE,
    create_booking,
    create_order,
    list_bookings,
    list_orders,
    update_status,
)
from restaurant_ai.storage import get_restaurant, load_data, new_restaurant, save_data

st.set_page_config(
    page_title="Restaurant AI",
    page_icon="🍽️",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.markdown(
    """
    <style>
    .block-container { max-width: 1100px; padding-top: 2rem; }
    .restaurant-ai-title { text-align: center; color: #1B5E20; margin-bottom: 0; }
    .restaurant-ai-subtitle { text-align: center; color: #4CAF50; margin-top: 0.25rem; }
    div[data-testid="stVerticalBlockBorderWrapper"] {
        border-radius: 16px;
    }
    .stButton > button { border-radius: 999px; min-height: 2.6rem; }
    @media (max-width: 640px) {
        .block-container { padding-left: 0.8rem; padding-right: 0.8rem; }
        .restaurant-ai-title { font-size: 2rem; }
        .stButton > button { width: 100%; }
    }
    </style>
    """,
    unsafe_allow_html=True,
)

MENU_COLUMNS = [
    "name",
    "category",
    "price",
    "price_half",
    "price_full",
    "veg",
    "spice_level",
    "popular",
    "available",
    "description",
    "image_url",
]
FAQ_COLUMNS = ["question", "answer", "keywords"]


def clean_records(frame: pd.DataFrame, columns: list[str]) -> list[dict]:
    """Convert a data-editor table back into clean JSON-ready records."""

    records = []
    for row in frame.to_dict("records"):
        record = {}
        for column in columns:
            value = row.get(column, "")
            if value is None or (isinstance(value, float) and math.isnan(value)):
                value = ""
            record[column] = value

        # Skip completely blank rows added in the editor.
        if not any(str(value).strip() for value in record.values()):
            continue

        for price_column in ("price", "price_half", "price_full"):
            if price_column in record:
                try:
                    price = float(record[price_column] or 0)
                except (TypeError, ValueError):
                    price = 0
                price = min(100000.0, max(0.0, price)) if math.isfinite(price) else 0
                record[price_column] = int(price) if price.is_integer() else price
        for boolean_column in ("veg", "popular", "available"):
            if boolean_column in record:
                value = record[boolean_column]
                record[boolean_column] = (
                    value.strip().lower() in {"true", "1", "yes"}
                    if isinstance(value, str) else bool(value)
                )
        if "name" in record and not str(record.get("name", "")).strip():
            continue
        records.append(record)
    if records and "name" in records[0]:
        seen = set()
        unique = []
        for record in records:
            key = (str(record.get("category", "")).strip().lower(), str(record.get("name", "")).strip().lower())
            if key not in seen:
                seen.add(key); unique.append(record)
        records = unique
    return records


def editor_frame(records: list[dict], columns: list[str]) -> pd.DataFrame:
    frame = pd.DataFrame(records, columns=columns)
    return frame.fillna("")


def get_setting(name: str, default: str = "") -> str:
    """Read a setting from environment first, then Streamlit Secrets."""

    value = os.getenv(name, "")
    if value:
        return value
    try:
        return str(st.secrets.get(name, default))
    except Exception:
        return default


def llm_config() -> LLMConfig:
    return LLMConfig(
        groq_api_key=get_setting("GROQ_API_KEY"),
        groq_model=get_setting("GROQ_MODEL", DEFAULT_GROQ_MODEL),
        gemini_api_key=get_setting("GEMINI_API_KEY") or get_setting("GOOGLE_API_KEY"),
        gemini_model=get_setting("GEMINI_MODEL", DEFAULT_GEMINI_MODEL),
    )


def cached_answer(restaurant: dict, question: str, history: list[dict]) -> str:
    """Cache answers per restaurant data version to save free API quota."""

    if "answer_cache" not in st.session_state:
        st.session_state.answer_cache = {}
    data_version = hashlib.sha256(
        json.dumps(restaurant, sort_keys=True, ensure_ascii=False).encode("utf-8")
    ).hexdigest()[:16]
    history_key = hashlib.sha256(
        json.dumps(history[-6:], sort_keys=True, ensure_ascii=False).encode("utf-8")
    ).hexdigest()[:12]
    cache_key = (
        restaurant.get("id", ""),
        data_version,
        " ".join(question.strip().lower().split()),
        history_key,
    )
    if len(st.session_state.answer_cache) > 100:
        st.session_state.answer_cache.clear()
    if cache_key not in st.session_state.answer_cache:
        st.session_state.answer_cache[cache_key] = answer_question(
            restaurant,
            question,
            history=history,
            llm_config=llm_config(),
        )
    return st.session_state.answer_cache[cache_key]


def get_cart(restaurant_id: str) -> dict:
    """One cart per restaurant, kept only in this browser session."""

    if "carts" not in st.session_state:
        st.session_state.carts = {}
    return st.session_state.carts.setdefault(restaurant_id, {})


def handle_chat_question(restaurant: dict, question: str, history: list[dict]) -> str:
    """Chat actions first (cart/booking), then normal smart answers."""

    text = question.strip().lower()
    protected = response_protection_answer(
        restaurant.get("profile", {}).get("name") or "this restaurant", question
    )
    if protected:
        return protected
    cart = get_cart(restaurant.get("id", ""))
    if any(phrase in text for phrase in ("show cart", "my cart", "mera cart", "cart dikhao")):
        if not cart:
            return "Your cart is empty. Add dishes from the **Menu** tab, or say: `Add 2 Chur Chur Naan to cart`."
        lines = [
            f"- **{item['name']}** ({item['variant']}) × {item['quantity']} — {format_money(item['line_total'])}"
            for item in cart_items(cart)
        ]
        return "Your cart:\n" + "\n".join(lines) + f"\n\n**Total: {format_money(cart_total(cart))}**\n\nOpen the **Order** tab to place the order request."
    parsed = parse_add_request(question, restaurant.get("menu", []))
    if parsed:
        item, variant, quantity = parsed
        try:
            added = add_to_cart(cart, item, variant, quantity)
        except ValueError as error:
            return str(error)
        return (
            f"Added **{added['name']}** ({added['variant']}) × {quantity} to your cart. "
            f"Cart total is now **{format_money(cart_total(cart))}**. "
            "Open the **Order** tab to place the order request."
        )
    if any(word in text for word in ("table book", "book a table", "book table", "reservation", "table booking")):
        return (
            "You can request a table from the **Book Table** tab. "
            "Add your name, phone, date, time, and guests; the restaurant will confirm it."
        )
    return cached_answer(restaurant, question, history)



# ---------------------------------------------------------------------------
# Load data and choose a restaurant
# ---------------------------------------------------------------------------
try:
    data = load_data()
    st.session_state.data = data
except Exception as error:
    st.error(f"Restaurant data could not be loaded: {error}")
    st.stop()
restaurants = data.get("restaurants", [])
if not restaurants:
    st.error("No restaurant data found. Please check data/restaurants.json.")
    st.stop()

restaurant_ids = [restaurant["id"] for restaurant in restaurants]
if st.session_state.get("selected_restaurant_id") not in restaurant_ids:
    st.session_state.selected_restaurant_id = restaurant_ids[0]

with st.sidebar:
    st.title("🍽️ Restaurant AI")
    st.caption("One chatbot for any restaurant or cafe.")
    selected_id = st.selectbox(
        "Choose restaurant / cafe",
        restaurant_ids,
        key="selected_restaurant_id",
        format_func=lambda restaurant_id: get_restaurant(data, restaurant_id)["profile"].get(
            "name", restaurant_id
        ),
    )
    st.caption(f"Restaurant ID: `{selected_id}`")
    st.info(
        "Use this Restaurant ID in the website widget embed code. "
        "Admin Panel has a ready-to-copy code generator."
    )
    st.caption(f"Smart AI: {llm_config().provider_label}")
    st.caption("Local menu/FAQ answers work even without an API key.")
    sidebar_cart = st.session_state.get("carts", {}).get(selected_id, {})
    if sidebar_cart:
        st.success(
            f"🛒 Cart: {cart_count(sidebar_cart)} item(s) • "
            f"{format_money(cart_total(sidebar_cart))}"
        )

restaurant = get_restaurant(data, selected_id)
profile = restaurant.get("profile", {})

st.markdown(
    f"<h1 class='restaurant-ai-title'>{html.escape(str(profile.get('name', 'Restaurant AI')))}</h1>",
    unsafe_allow_html=True,
)
if profile.get("tagline"):
    st.markdown(
        f"<h3 class='restaurant-ai-subtitle'>{html.escape(str(profile['tagline']))}</h3>",
        unsafe_allow_html=True,
    )
st.caption("Powered by Restaurant AI — answers come from this restaurant's own admin data.")

metric_columns = st.columns(4)
metric_columns[0].metric("🕒 Timings", f"{profile.get('opening_time', '-')} - {profile.get('closing_time', '-')}")
metric_columns[1].metric("📍 Address", profile.get("address") or "Not added")
metric_columns[2].metric("⭐ Rating", profile.get("rating") or "Not added")
metric_columns[3].metric("☎ Contact", profile.get("phone") or "Not added")

chat_tab, menu_tab, order_tab, booking_tab, admin_tab = st.tabs(
    ["💬 Chat", "🍛 Menu", "🛒 Order", "📅 Book Table", "⚙️ Admin Panel"]
)

# ---------------------------------------------------------------------------
# Customer chat
# ---------------------------------------------------------------------------
with chat_tab:
    if "chat_history" not in st.session_state:
        st.session_state.chat_history = {}
    history = st.session_state.chat_history.setdefault(selected_id, [])

    st.write("Try one of these, or ask your own question:")
    suggestions = [
        "Show me the menu",
        "Sabse accha dish kya hai?",
        "Family dinner ke liye recommend karo",
        "Veg dishes under ₹200",
        "Add 2 Chur Chur Naan to cart",
        "Table book karna hai",
    ]
    for row_start in range(0, len(suggestions), 3):
        suggestion_columns = st.columns(3)
        for column, suggestion in zip(
            suggestion_columns, suggestions[row_start : row_start + 3]
        ):
            if column.button(suggestion, key=f"suggestion-{selected_id}-{suggestion}"):
                answer = handle_chat_question(restaurant, suggestion, history)
                history.append({"role": "user", "content": suggestion})
                history.append({"role": "assistant", "content": answer})
                del history[:-50]
                st.rerun()
    if history and st.button("Clear chat", key=f"clear-chat-{selected_id}"):
        history.clear()
        st.rerun()

    for message in history:
        with st.chat_message(message["role"]):
            st.markdown(message["content"])

    question = st.chat_input(f"Ask anything about {profile.get('name', 'this restaurant')}...")
    if question:
        answer = handle_chat_question(restaurant, question, history)
        history.append({"role": "user", "content": question})
        history.append({"role": "assistant", "content": answer})
        del history[:-50]
        st.rerun()

# ---------------------------------------------------------------------------
# Menu
# ---------------------------------------------------------------------------
with menu_tab:
    available_menu = [
        item for item in restaurant.get("menu", []) if item.get("available", True)
    ]
    if available_menu:
        categories = ["All categories"] + sorted(
            {str(item.get("category") or "Menu") for item in available_menu}
        )
        filter_columns = st.columns(2)
        chosen_category = filter_columns[0].selectbox(
            "Category", categories, key=f"menu-category-{selected_id}"
        )
        search_text = filter_columns[1].text_input(
            "Search dish", key=f"menu-search-{selected_id}"
        ).strip().lower()
        if chosen_category != "All categories":
            available_menu = [
                item for item in available_menu if item.get("category") == chosen_category
            ]
        if search_text:
            available_menu = [
                item
                for item in available_menu
                if search_text in str(item.get("name", "")).lower()
            ]
    if not available_menu:
        st.info("No dishes match. The admin may not have added this menu yet.")
    else:
        cart = get_cart(selected_id)
        if cart:
            st.success(
                f"🛒 Cart: {cart_count(cart)} item(s) • {format_money(cart_total(cart))} "
                "— open the Order tab to place your order request."
            )
        shown_menu = available_menu
        if len(shown_menu) > 24:
            st.caption(
                f"Showing first 24 of {len(shown_menu)} dishes. "
                "Use search or category to see more."
            )
            shown_menu = shown_menu[:24]
        for row_start in range(0, len(shown_menu), 3):
            card_columns = st.columns(3)
            for offset, (column, item) in enumerate(zip(card_columns, shown_menu[row_start : row_start + 3])):
                with column:
                    with st.container(border=True):
                        if str(item.get("image_url", "")).startswith(("https://", "http://")):
                            try:
                                st.image(item["image_url"], width="stretch")
                            except Exception:
                                pass
                        popular_star = " ⭐" if item.get("popular") else ""
                        st.markdown(f"### {html.escape(str(item.get('name', '')))}{popular_star}")
                        st.caption(
                            f"{item.get('category', 'Menu')} • "
                            f"{'🟢 Veg' if item.get('veg', True) else '🔴 Non-veg'} • "
                            f"{item.get('spice_level', 'Medium')} spice"
                        )
                        if item.get("description"):
                            st.write(item["description"])
                        st.markdown(f"**{format_price(item)}**")
                        variants = dish_variants(item)
                        safe_key = str(row_start + offset) + "-" + "".join(
                            char if char.isalnum() else "-"
                            for char in str(item.get("name", "dish")).lower()
                        )
                        if variants:
                            variant_labels = [
                                f"{name} — {format_money(price)}" for name, price in variants
                            ]
                            chosen_label = st.selectbox(
                                "Size",
                                variant_labels,
                                key=f"variant-{selected_id}-{safe_key}",
                                label_visibility="collapsed",
                            )
                            chosen_variant = variants[variant_labels.index(chosen_label)][0]
                            quantity = st.number_input(
                                "Quantity",
                                min_value=1,
                                max_value=20,
                                value=1,
                                key=f"qty-{selected_id}-{safe_key}",
                            )
                            if st.button(
                                "Add to cart",
                                key=f"add-{selected_id}-{safe_key}",
                                type="primary",
                            ):
                                try:
                                    add_to_cart(cart, item, chosen_variant, int(quantity))
                                except ValueError as error:
                                    st.error(str(error)); st.stop()
                                st.success(
                                    f"Added {item.get('name')} × {int(quantity)}. "
                                    f"Cart total: {format_money(cart_total(cart))}"
                                )
                                st.rerun()
                        else:
                            st.caption("Price is MRP / not added, so online cart is not available for this item.")



# ---------------------------------------------------------------------------
# Order cart
# ---------------------------------------------------------------------------
with order_tab:
    cart = get_cart(selected_id)
    st.subheader(f"Your order — {profile.get('name', 'Restaurant')}")
    flash = st.session_state.pop(f"flash-{selected_id}", None)
    if flash:
        st.success(flash)
    if not cart:
        st.info("Your cart is empty. Add dishes from the Menu tab, or ask in Chat: “Add 2 Chur Chur Naan to cart”.")
    else:
        for item in cart_items(cart):
            row = st.columns([4, 2, 2, 1])
            row[0].markdown(
                f"**{item['name']}** ({item['variant']})  \n"
                f"{format_money(item['unit_price'])} each"
            )
            new_quantity = row[1].number_input(
                "Quantity",
                min_value=0,
                max_value=50,
                value=int(item["quantity"]),
                key=f"cart-qty-{selected_id}-{item['key']}",
            )
            row[2].markdown(f"**{format_money(item['line_total'])}**")
            if row[3].button("Remove", key=f"cart-remove-{selected_id}-{item['key']}"):
                set_cart_quantity(cart, item["key"], 0)
                st.rerun()
            if int(new_quantity) != int(item["quantity"]):
                set_cart_quantity(cart, item["key"], int(new_quantity))
                st.rerun()

        total = cart_total(cart)
        st.markdown(f"### Total: {format_money(total)}")
        st.caption(
            "This is an order request. Taxes, delivery charge, and final "
            "confirmation are as confirmed by the restaurant. No online payment is taken here."
        )
        if st.button("Clear cart", key=f"clear-cart-{selected_id}"):
            cart.clear()
            st.rerun()

        st.subheader("Your details")
        order_name = st.text_input("Your name", key=f"order-name-{selected_id}", max_chars=100)
        order_phone = st.text_input("Phone / WhatsApp", key=f"order-phone-{selected_id}", max_chars=30)
        order_type = st.selectbox(
            "Order type",
            ["Pickup", "Home delivery", "Dine-in"],
            key=f"order-type-{selected_id}",
        )
        order_address = ""
        if order_type == "Home delivery":
            order_address = st.text_area("Delivery address", key=f"order-address-{selected_id}", max_chars=500)
            if not profile.get("home_delivery"):
                st.warning("Home delivery is not marked available by this restaurant admin. The restaurant may still confirm or decline this request.")
        order_note = st.text_area("Note for restaurant (optional)", key=f"order-note-{selected_id}", max_chars=500)
        if st.button("Place order request", type="primary", key=f"place-order-{selected_id}"):
            phone_digits = re.sub(r"\D", "", order_phone)
            if not order_name.strip() or not order_phone.strip():
                st.error("Please add your name and phone/WhatsApp.")
            elif not (10 <= len(phone_digits) <= 15 and len(set(phone_digits)) > 1):
                st.error("Please enter a valid phone/WhatsApp number.")
            elif order_type == "Home delivery" and not order_address.strip():
                st.error("Please add the delivery address.")
            elif order_type == "Home delivery" and not profile.get("home_delivery"):
                st.error("Home delivery is not available for this restaurant yet.")
            else:
                fresh_cart = {}
                try:
                    for line in cart_items(cart):
                        match = next((dish for dish in restaurant.get("menu", []) if dish.get("available", True) and dish.get("name") == line["name"] and dish.get("category", "") == line.get("category", "")), None)
                        if not match:
                            raise ValueError(f"{line['name']} is no longer available. Please update your cart.")
                        add_to_cart(fresh_cart, match, line["variant"], int(line["quantity"]))
                except ValueError as error:
                    st.error(str(error)); st.stop()
                cart.clear(); cart.update(fresh_cart); total = cart_total(cart)
                order_key = st.session_state.setdefault(f"order-key-{selected_id}", secrets.token_hex(16))
                order = create_order(
                    selected_id,
                    profile.get("name", selected_id),
                    {
                        "name": order_name.strip(),
                        "phone": order_phone.strip(),
                        "order_type": order_type,
                        "address": order_address.strip(),
                        "note": order_note.strip(),
                        "idempotency_key": order_key,
                    },
                    cart_items(cart),
                    total,
                )
                cart.clear()
                st.session_state.pop(f"order-key-{selected_id}", None)
                st.session_state[f"flash-{selected_id}"] = (
                    f"Order request placed. Your order ID is **{order['id']}**. "
                    "Please keep it safe; the restaurant will confirm your order."
                )
                st.rerun()

# ---------------------------------------------------------------------------
# Table booking
# ---------------------------------------------------------------------------
with booking_tab:
    st.subheader(f"Book a table — {profile.get('name', 'Restaurant')}")
    st.caption(
        f"Timings: {profile.get('opening_time', '-')} - {profile.get('closing_time', '-')}"
        + (f" • Seating capacity: {profile.get('seating_capacity')}" if profile.get("seating_capacity") else "")
    )
    if not profile.get("table_booking"):
        st.warning("Table booking is not marked available by this restaurant admin. You can still send a request, and the restaurant may confirm or decline it.")
    booking_name = st.text_input("Your name", key=f"booking-name-{selected_id}", max_chars=100)
    booking_phone = st.text_input("Phone / WhatsApp", key=f"booking-phone-{selected_id}", max_chars=30)
    booking_columns = st.columns(3)
    booking_date = booking_columns[0].date_input(
        "Date",
        value=date.today(),
        min_value=date.today(),
        max_value=date.today() + timedelta(days=90),
        key=f"booking-date-{selected_id}",
    )
    booking_time = booking_columns[1].time_input(
        "Time", value=time(19, 0), key=f"booking-time-{selected_id}"
    )
    booking_guests = booking_columns[2].number_input(
        "Guests", min_value=1, max_value=100, value=2, key=f"booking-guests-{selected_id}"
    )
    booking_note = st.text_area(
        "Note (optional) — e.g. window seat, birthday, wheelchair access",
        key=f"booking-note-{selected_id}", max_chars=500,
    )
    if st.button("Request table booking", type="primary", key=f"request-booking-{selected_id}"):
        errors = validate_booking(profile, booking_date, booking_time, int(booking_guests))
        if not profile.get("table_booking"):
            errors.insert(0, "Table booking is not available for this restaurant yet.")
        phone_digits = re.sub(r"\D", "", booking_phone)
        if not (10 <= len(phone_digits) <= 15 and len(set(phone_digits)) > 1):
            errors.insert(0, "Please enter a valid phone/WhatsApp number.")
        if not booking_name.strip() or not booking_phone.strip():
            errors.insert(0, "Please add your name and phone/WhatsApp.")
        if errors:
            for error in errors:
                st.error(error)
        else:
            booking_key = st.session_state.setdefault(f"booking-key-{selected_id}", secrets.token_hex(16))
            booking = create_booking(
                selected_id,
                profile.get("name", selected_id),
                {"name": booking_name.strip(), "phone": booking_phone.strip(), "idempotency_key": booking_key},
                booking_date.isoformat(),
                booking_time.strftime("%I:%M %p"),
                int(booking_guests),
                booking_note.strip(),
            )
            st.session_state.pop(f"booking-key-{selected_id}", None)
            st.success(
                f"Table booking request sent. Your booking ID is **{booking['id']}** "
                f"for {booking_date.strftime('%d %b %Y')} at {booking_time.strftime('%I:%M %p')} "
                f"for {int(booking_guests)} guest(s). The restaurant will confirm it."
            )

# ---------------------------------------------------------------------------
# Admin panel
# ---------------------------------------------------------------------------
with admin_tab:
    try:
        users = load_users()
    except Exception as error:
        st.error(f"Admin login data could not be loaded: {error}")
        st.stop()
    current_user = st.session_state.get("admin_user")
    if current_user:
        fresh_user = next((user for user in users if user.get("username") == current_user.get("username")), None)
        if not fresh_user or fresh_user.get("role") != current_user.get("role") or fresh_user.get("restaurant_id") != current_user.get("restaurant_id") or int(fresh_user.get("session_version") or 1) != int(current_user.get("session_version") or 1):
            st.session_state.pop("admin_user", None)
            current_user = None
            st.warning("Your admin session has expired. Please login again.")

    if not users:
        st.subheader("First-time setup: create the main admin")
        st.write(
            "This main (super) admin can manage every restaurant and create a "
            "separate login for each restaurant admin. Choose a strong password "
            "and do not share it in chat."
        )
        setup_username = st.text_input("Main admin username", key="setup-username")
        setup_password = st.text_input(
            f"Main admin password (at least {MIN_PASSWORD_LENGTH} characters)",
            type="password",
            key="setup-password",
        )
        setup_confirm = st.text_input(
            "Confirm password", type="password", key="setup-confirm"
        )
        if st.button("Create main admin", type="primary"):
            if setup_password != setup_confirm:
                st.error("Passwords do not match.")
            else:
                try:
                    create_user(users, setup_username, setup_password, SUPER_ADMIN)
                    save_users(users)
                    st.session_state.admin_user = authenticate(
                        users, setup_username, setup_password
                    )
                    st.success("Main admin created. You are now logged in.")
                    st.rerun()
                except ValueError as error:
                    st.error(str(error))

    elif not current_user:
        st.subheader("Admin login")
        st.caption(
            "Each restaurant admin has a separate login and can edit only "
            "their own restaurant. The main admin can manage all restaurants."
        )
        login_username = st.text_input("Username", key="login-username")
        login_password = st.text_input(
            "Password", type="password", key="login-password"
        )
        login_mfa_code = st.text_input(
            "Authenticator / recovery code (only if MFA is on for your login)",
            key="login-mfa-code",
        )
        if st.button("Login", type="primary"):
            logged_in_user, reason = authenticate_detailed(
                users, login_username, login_password, login_mfa_code.strip() or None
            )
            save_users(users)  # persist lockout counter / recovery-code use
            if logged_in_user:
                st.session_state.admin_user = logged_in_user
                st.rerun()
            elif reason == "locked":
                st.error(
                    "Too many wrong attempts. This login is locked for "
                    "15 minutes. Please wait and try again."
                )
            elif reason in {"mfa_required", "mfa_invalid"}:
                st.error(
                    "Password is correct, but a valid authenticator or "
                    "recovery code is also needed for this login."
                )
            else:
                st.error("Wrong username or password.")

    else:
        is_super_admin = current_user.get("role") == SUPER_ADMIN
        if is_super_admin:
            admin_restaurant_id = selected_id
        else:
            # A restaurant admin is locked to their own restaurant, even if
            # the customer-side sidebar shows a different restaurant.
            admin_restaurant_id = current_user.get("restaurant_id")

        admin_restaurant = get_restaurant(data, admin_restaurant_id)
        if not admin_restaurant or not can_manage_restaurant(
            current_user, admin_restaurant_id
        ):
            st.error("Your login is not linked to a restaurant. Please contact the main admin.")
        else:
            admin_profile = admin_restaurant.get("profile", {})
            role_label = "Main admin (all restaurants)" if is_super_admin else "Restaurant admin"
            st.success(
                f"Logged in as **{current_user['username']}** — {role_label}. "
                f"You are editing **{admin_profile.get('name', admin_restaurant_id)}**."
            )
            if st.button("Logout"):
                st.session_state.pop("admin_user", None)
                st.rerun()

            with st.expander("🔑 Change my password"):
                current_password = st.text_input(
                    "Current password", type="password", key="change-current-password"
                )
                new_password = st.text_input(
                    f"New password (at least {MIN_PASSWORD_LENGTH} characters)",
                    type="password",
                    key="change-new-password",
                )
                confirm_new_password = st.text_input(
                    "Confirm new password", type="password", key="change-confirm-password"
                )
                if st.button("Change password"):
                    if new_password != confirm_new_password:
                        st.error("New passwords do not match."); st.stop()
                    try:
                        change_password(
                            users,
                            current_user["username"],
                            current_password,
                            new_password,
                        )
                        save_users(users)
                        st.session_state.pop("admin_user", None)
                        st.success("Password changed. Please login again with the new password.")
                        st.rerun()
                    except ValueError as error:
                        st.error(str(error))

            with st.expander("🛡️ Login security (MFA)"):
                fresh_me = next(
                    (u for u in users if u.get("username") == current_user["username"]),
                    {},
                )
                if fresh_me.get("totp_enabled"):
                    st.success("MFA (authenticator app) is ON for your login.")
                    st.caption(
                        "Keep your recovery codes somewhere safe and private. "
                        "Each recovery code works only once."
                    )
                    disable_password = st.text_input(
                        "Your password (to disable MFA)", type="password",
                        key="mfa-disable-password",
                    )
                    disable_code = st.text_input(
                        "Authenticator / recovery code (to disable MFA)",
                        key="mfa-disable-code",
                    )
                    if st.button("Disable MFA"):
                        try:
                            disable_totp(users, current_user["username"],
                                         disable_password, disable_code.strip())
                            save_users(users)
                            st.session_state.pop("admin_user", None)
                            st.success("MFA disabled. Please login again.")
                            st.rerun()
                        except ValueError as error:
                            st.error(str(error))
                else:
                    st.write(
                        "Optional but recommended: add an authenticator app "
                        "(Google Authenticator, Authy, 1Password) so a leaked "
                        "password alone cannot open this login."
                    )
                    if st.button("Start MFA setup"):
                        secret, uri = begin_totp_enrollment(
                            users, current_user["username"]
                        )
                        save_users(users)
                        st.session_state.mfa_setup_secret = secret
                        st.session_state.mfa_setup_uri = uri
                    if st.session_state.get("mfa_setup_secret"):
                        st.write(
                            "1. In your authenticator app, add an account by "
                            "entering this secret key (or open the otpauth link "
                            "on the phone with the app):"
                        )
                        st.code(st.session_state.mfa_setup_secret)
                        st.code(st.session_state.mfa_setup_uri)
                        st.write("2. Enter the 6-digit code the app shows:")
                        confirm_code = st.text_input(
                            "6-digit code", key="mfa-confirm-code"
                        )
                        if st.button("Confirm and turn MFA on"):
                            try:
                                recovery_codes = confirm_totp_enrollment(
                                    users, current_user["username"],
                                    confirm_code.strip(),
                                )
                                save_users(users)
                                st.session_state.pop("mfa_setup_secret", None)
                                st.session_state.pop("mfa_setup_uri", None)
                                st.session_state.pop("admin_user", None)
                                st.success(
                                    "MFA is ON. Save these one-time recovery "
                                    "codes privately now — they are shown only "
                                    "once. Then login again with password + code."
                                )
                                st.code("\n".join(recovery_codes))
                            except ValueError as error:
                                st.error(str(error))

            if is_super_admin:
                with st.expander("➕ Add a new restaurant / cafe"):
                    new_name = st.text_input(
                        "New restaurant or cafe name", key="new_restaurant_name"
                    )
                    if st.button("Create restaurant"):
                        if not new_name.strip():
                            st.error("Please enter a name first.")
                        else:
                            fresh_data = load_data()
                            if any(str(r.get("profile", {}).get("name", "")).strip().lower() == new_name.strip().lower() for r in fresh_data["restaurants"]):
                                st.error("A restaurant with this name already exists."); st.stop()
                            created = new_restaurant(fresh_data, new_name)
                            fresh_data["restaurants"].append(created)
                            save_data(fresh_data)
                            st.session_state.data = fresh_data
                            st.session_state.selected_restaurant_id = created["id"]
                            st.success(
                                f"Created {new_name}. Now fill in its details below "
                                "and create its separate admin login."
                            )
                            st.rerun()

                with st.expander("👤 Create separate login for this restaurant"):
                    st.write(
                        "This login will be linked only to "
                        f"**{admin_profile.get('name', admin_restaurant_id)}** "
                        f"(`{admin_restaurant_id}`)."
                    )
                    restaurant_admin_username = st.text_input(
                        "Restaurant admin username", key="restaurant-admin-username"
                    )
                    restaurant_admin_password = st.text_input(
                        f"Temporary password (at least {MIN_PASSWORD_LENGTH} characters)",
                        type="password",
                        key="restaurant-admin-password",
                    )
                    if st.button("Create restaurant admin login"):
                        try:
                            create_user(
                                users,
                                restaurant_admin_username,
                                restaurant_admin_password,
                                RESTAURANT_ADMIN,
                                restaurant_id=admin_restaurant_id,
                            )
                            save_users(users)
                            st.success(
                                "Restaurant admin login created. Share the username "
                                "and temporary password privately, and ask them to "
                                "change the password after first login."
                            )
                            st.rerun()
                        except ValueError as error:
                            st.error(str(error))

                    st.write("Existing admin logins:")
                    st.dataframe(
                        pd.DataFrame(
                            [
                                {
                                    "Username": user.get("username", ""),
                                    "Role": user.get("role", ""),
                                    "Restaurant ID": user.get("restaurant_id") or "All restaurants",
                                }
                                for user in users
                            ]
                        ),
                        width="stretch",
                        hide_index=True,
                    )

            with st.expander("🌐 Website widget embed code"):
                st.write(
                    "Paste this code before `</body>` on the restaurant website. "
                    "Only the Restaurant ID changes for each restaurant/cafe."
                )
                embed_api_url = st.text_input(
                    "Restaurant AI API URL",
                    value="http://localhost:8000",
                    key=f"embed-api-url-{admin_restaurant_id}",
                    help="After deployment, replace localhost with your live API domain.",
                ).strip().rstrip("/")
                embed_color = st.color_picker(
                    "Widget colour",
                    value="#1B5E20",
                    key=f"embed-color-{admin_restaurant_id}",
                )
                if not embed_api_url.startswith(("https://", "http://")):
                    st.error("API URL must start with http:// or https://")
                    embed_api_url = "http://localhost:8000"
                embed_code = f"""<script
  src="{html.escape(embed_api_url, quote=True)}/widget.js"
  data-restaurant-id="{html.escape(str(admin_restaurant_id), quote=True)}"
  data-api-url="{html.escape(embed_api_url, quote=True)}"
  data-color="{html.escape(embed_color, quote=True)}">
</script>"""
                st.code(embed_code, language="html")
                st.caption(
                    "No API key goes in this code. Groq/Gemini keys stay only "
                    "in backend environment variables / deployment secrets. "
                    "For a new restaurant website, its exact origin "
                    "(https://their-domain) must also be added to the API "
                    "host's ALLOWED_ORIGINS, or the widget will be blocked."
                )

            st.subheader("Orders and table bookings")
            st.caption(
                "Only this restaurant's requests are shown here. Customer details "
                "stay in private local files and are never pushed to GitHub."
            )
            try:
                orders = list_orders(admin_restaurant_id)
                bookings = list_bookings(admin_restaurant_id)
            except Exception as error:
                st.error(str(error)); orders = []; bookings = []
            show_count = st.selectbox("Show records", [20, 50, 100, 500], index=0, key="admin-record-count")
            order_column, booking_column = st.columns(2)
            with order_column:
                st.markdown(f"#### 🛒 Orders ({len(orders)})")
                if not orders:
                    st.info("No order requests yet.")
                for order in orders[:show_count]:
                    customer = order.get("customer", {}) if isinstance(order.get("customer", {}), dict) else {}
                    with st.expander(
                        f"{order.get('id')} • {order.get('status')} • {format_money(float(order.get('total') or 0))}"
                    ):
                        st.text(f"{customer.get('name', '')} • {customer.get('phone', '')} • {customer.get('order_type', '')}")
                        if customer.get("address"):
                            st.text(f"Address: {customer['address']}")
                        if customer.get("note"):
                            st.text(f"Note: {customer['note']}")
                        for item in order.get("items", []) if isinstance(order.get("items", []), list) else []:
                            if isinstance(item, dict):
                                try: line_total = float(item.get("line_total") or 0)
                                except (TypeError, ValueError): line_total = 0
                                st.text(f"- {item.get('name')} ({item.get('variant')}) × {item.get('quantity')} — {format_money(line_total)}")
                        new_status = st.selectbox(
                            "Order status",
                            ORDER_STATUSES,
                            index=ORDER_STATUSES.index(order.get("status", "New"))
                            if order.get("status", "New") in ORDER_STATUSES else 0,
                            key=f"order-status-{order.get('id')}",
                        )
                        if st.button("Update order status", key=f"update-order-{order.get('id')}"):
                            updated = update_status(order["id"], new_status, ORDERS_FILE, admin_restaurant_id)
                            st.success("Order status updated." if updated else "Order was not found.")
                            st.rerun()
            with booking_column:
                st.markdown(f"#### 📅 Table bookings ({len(bookings)})")
                if not bookings:
                    st.info("No table booking requests yet.")
                for booking in bookings[:show_count]:
                    customer = booking.get("customer", {}) if isinstance(booking.get("customer", {}), dict) else {}
                    with st.expander(
                        f"{booking.get('id')} • {booking.get('status')} • "
                        f"{booking.get('date')} {booking.get('time')}"
                    ):
                        st.text(f"{customer.get('name', '')} • {customer.get('phone', '')} • {booking.get('guests')} guest(s)")
                        if booking.get("note"):
                            st.text(f"Note: {booking['note']}")
                        new_status = st.selectbox(
                            "Booking status",
                            BOOKING_STATUSES,
                            index=BOOKING_STATUSES.index(booking.get("status", "New"))
                            if booking.get("status", "New") in BOOKING_STATUSES else 0,
                            key=f"booking-status-{booking.get('id')}",
                        )
                        if st.button("Update booking status", key=f"update-booking-{booking.get('id')}"):
                            updated = update_status(booking["id"], new_status, BOOKINGS_FILE, admin_restaurant_id)
                            st.success("Booking status updated." if updated else "Booking was not found.")
                            st.rerun()

            admin_flash = st.session_state.pop("admin-flash", None)
            if admin_flash:
                st.success(admin_flash)
            st.subheader(f"Edit {admin_profile.get('name', 'restaurant')}")

            key = admin_restaurant_id  # Keeps each restaurant's form values separate.
            left, right = st.columns(2)
            with left:
                edited_profile = {
                    "name": st.text_input("Restaurant / cafe name", admin_profile.get("name", ""), key=f"name-{key}"),
                    "tagline": st.text_input("Tagline", admin_profile.get("tagline", ""), key=f"tagline-{key}"),
                    "type": st.text_input("Type (e.g. Pure Veg Restaurant, Cafe)", admin_profile.get("type", ""), key=f"type-{key}"),
                    "opening_time": st.text_input("Opening time", admin_profile.get("opening_time", ""), key=f"opening-{key}"),
                    "closing_time": st.text_input("Closing time", admin_profile.get("closing_time", ""), key=f"closing-{key}"),
                    "phone": st.text_input("Phone / WhatsApp", admin_profile.get("phone", ""), key=f"phone-{key}"),
                    "email": st.text_input("Email", admin_profile.get("email", ""), key=f"email-{key}"),
                    "rating": st.text_input("Rating", str(admin_profile.get("rating", "")), key=f"rating-{key}"),
                }
            with right:
                edited_profile.update(
                    {
                        "address": st.text_area("Address", admin_profile.get("address", ""), key=f"address-{key}"),
                        "location_url": st.text_input("Location / Google Maps link", admin_profile.get("location_url", ""), key=f"location-{key}"),
                        "description": st.text_area("About / description", admin_profile.get("description", ""), key=f"description-{key}"),
                        "seating_capacity": st.number_input(
                            "Seating capacity",
                            min_value=0,
                            value=int(admin_profile.get("seating_capacity")) if str(admin_profile.get("seating_capacity") or "").strip().isdigit() else 0,
                            key=f"seating-{key}",
                        ),
                    }
                )

            facility_columns = st.columns(3)
            edited_profile["parking"] = facility_columns[0].checkbox(
                "Parking available", bool(admin_profile.get("parking")), key=f"parking-{key}"
            )
            edited_profile["home_delivery"] = facility_columns[1].checkbox(
                "Home delivery", bool(admin_profile.get("home_delivery")), key=f"delivery-{key}"
            )
            edited_profile["table_booking"] = facility_columns[2].checkbox(
                "Table booking", bool(admin_profile.get("table_booking")), key=f"booking-{key}"
            )
            edited_profile["parking_details"] = st.text_input(
                "Parking details", admin_profile.get("parking_details", ""), key=f"parking-details-{key}"
            )
            edited_profile["booking_details"] = st.text_input(
                "Table booking details", admin_profile.get("booking_details", ""), key=f"booking-details-{key}"
            )
            edited_profile["timezone"] = st.text_input(
                "Timezone (e.g. Asia/Kolkata)", admin_profile.get("timezone", ""), key=f"timezone-{key}"
            )

            st.subheader("Menu table")
            st.caption(
                "Add/edit dishes here. Tick **popular** for most-preferred dishes. "
                "Use price 0 only when the price is not added yet."
            )
            edited_menu_frame = st.data_editor(
                editor_frame(admin_restaurant.get("menu", []), MENU_COLUMNS),
                num_rows="dynamic",
                width="stretch",
                hide_index=True,
                key=f"menu-editor-{key}",
                column_config={
                    "name": st.column_config.TextColumn("Dish name", required=True),
                    "category": st.column_config.TextColumn("Category"),
                    "price": st.column_config.NumberColumn("Price / Half (₹)", min_value=0),
                    "price_half": st.column_config.NumberColumn("Half price (₹)", min_value=0),
                    "price_full": st.column_config.NumberColumn("Full price (₹)", min_value=0),
                    "veg": st.column_config.CheckboxColumn("Veg"),
                    "spice_level": st.column_config.SelectboxColumn(
                        "Spice level", options=["Mild", "Medium", "Spicy"]
                    ),
                    "popular": st.column_config.CheckboxColumn("Popular ⭐"),
                    "available": st.column_config.CheckboxColumn("Available"),
                    "description": st.column_config.TextColumn("Description"),
                    "image_url": st.column_config.TextColumn("Image URL"),
                },
            )

            st.subheader("FAQs")
            st.caption("Keywords help the chatbot match customer questions, e.g. `parking, car, bike`.")
            edited_faq_frame = st.data_editor(
                editor_frame(admin_restaurant.get("faqs", []), FAQ_COLUMNS),
                num_rows="dynamic",
                width="stretch",
                hide_index=True,
                key=f"faq-editor-{key}",
                column_config={
                    "question": st.column_config.TextColumn("Question", required=True),
                    "answer": st.column_config.TextColumn("Answer", required=True),
                    "keywords": st.column_config.TextColumn("Keywords (comma separated)"),
                },
            )

            if st.button("💾 Save all changes", type="primary"):
                if not can_manage_restaurant(current_user, admin_restaurant_id):
                    st.error("You do not have permission to edit this restaurant.")
                elif not edited_profile["name"].strip():
                    st.error("Restaurant name cannot be empty.")
                elif edited_profile.get("location_url") and not edited_profile["location_url"].startswith(("https://", "http://")):
                    st.error("Location link must start with http:// or https://")
                else:
                    fresh_data = load_data()
                    fresh_restaurant = get_restaurant(fresh_data, admin_restaurant_id)
                    if not fresh_restaurant:
                        st.error("This restaurant no longer exists. Please refresh."); st.stop()
                    fresh_restaurant["profile"] = edited_profile
                    fresh_restaurant["menu"] = clean_records(edited_menu_frame, MENU_COLUMNS)
                    fresh_restaurant["faqs"] = clean_records(edited_faq_frame, FAQ_COLUMNS)
                    save_data(fresh_data)
                    st.session_state.data = fresh_data
                    st.session_state["admin-flash"] = (
                        "Saved. Go to Customer Chat and ask a question — "
                        "the chatbot will now use the updated details."
                    )
                    st.rerun()

            fresh_backup = load_data()
            backup_data = fresh_backup if is_super_admin else {"scope": "single-restaurant", "restaurant_id": admin_restaurant_id, "restaurants": [get_restaurant(fresh_backup, admin_restaurant_id)]}
            st.download_button(
                "⬇️ Download data backup (JSON)",
                data=json.dumps(backup_data, indent=2, ensure_ascii=False),
                file_name=("all-restaurants-backup.json" if is_super_admin else f"{admin_restaurant_id}-backup.json"),
                mime="application/json",
            )
            st.caption(
                "Note: on free Streamlit Cloud, saved files can reset when the app restarts. "
                "A real database will be added before real restaurants use this."
            )
