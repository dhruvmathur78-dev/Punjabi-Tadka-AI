"""Restaurant AI — standalone app (Updates 1-3).

One app, two sides:
- Customer side: chat, menu cards, order cart, and table booking.
- Admin side: the restaurant admin adds/edits profile, timings, menu table,
  popular dishes, and FAQs. The chatbot answers from that data only.

Punjabi Tadka is the demo restaurant. Any restaurant/cafe can be added.
"""

from __future__ import annotations

import hashlib
import json
import math
import os
from datetime import date, time, timedelta

import pandas as pd
import streamlit as st

from restaurant_ai.auth import (
    RESTAURANT_ADMIN,
    SUPER_ADMIN,
    authenticate,
    can_manage_restaurant,
    change_password,
    create_user,
    load_users,
    save_users,
)
from restaurant_ai.chat_engine import answer_question, format_price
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
                record[price_column] = int(price) if price.is_integer() else price
        for boolean_column in ("veg", "popular", "available"):
            if boolean_column in record:
                record[boolean_column] = bool(record[boolean_column])
        records.append(record)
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
    cache_key = (
        restaurant.get("id", ""),
        data_version,
        " ".join(question.strip().lower().split()),
    )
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
if "data" not in st.session_state:
    st.session_state.data = load_data()

data = st.session_state.data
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
    f"<h1 class='restaurant-ai-title'>{profile.get('name', 'Restaurant AI')}</h1>",
    unsafe_allow_html=True,
)
if profile.get("tagline"):
    st.markdown(
        f"<h3 class='restaurant-ai-subtitle'>{profile['tagline']}</h3>",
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
            for column, item in zip(card_columns, shown_menu[row_start : row_start + 3]):
                with column:
                    with st.container(border=True):
                        if item.get("image_url"):
                            st.image(item["image_url"], width="stretch")
                        popular_star = " ⭐" if item.get("popular") else ""
                        st.markdown(f"### {item.get('name', '')}{popular_star}")
                        st.caption(
                            f"{item.get('category', 'Menu')} • "
                            f"{'🟢 Veg' if item.get('veg', True) else '🔴 Non-veg'} • "
                            f"{item.get('spice_level', 'Medium')} spice"
                        )
                        if item.get("description"):
                            st.write(item["description"])
                        st.markdown(f"**{format_price(item)}**")
                        variants = dish_variants(item)
                        safe_key = "".join(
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
                                add_to_cart(cart, item, chosen_variant, int(quantity))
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
        order_name = st.text_input("Your name", key=f"order-name-{selected_id}")
        order_phone = st.text_input("Phone / WhatsApp", key=f"order-phone-{selected_id}")
        order_type = st.selectbox(
            "Order type",
            ["Pickup", "Home delivery", "Dine-in"],
            key=f"order-type-{selected_id}",
        )
        order_address = ""
        if order_type == "Home delivery":
            order_address = st.text_area("Delivery address", key=f"order-address-{selected_id}")
            if not profile.get("home_delivery"):
                st.warning("Home delivery is not marked available by this restaurant admin. The restaurant may still confirm or decline this request.")
        order_note = st.text_area("Note for restaurant (optional)", key=f"order-note-{selected_id}")
        if st.button("Place order request", type="primary", key=f"place-order-{selected_id}"):
            if not order_name.strip() or not order_phone.strip():
                st.error("Please add your name and phone/WhatsApp.")
            elif order_type == "Home delivery" and not order_address.strip():
                st.error("Please add the delivery address.")
            else:
                order = create_order(
                    selected_id,
                    profile.get("name", selected_id),
                    {
                        "name": order_name.strip(),
                        "phone": order_phone.strip(),
                        "order_type": order_type,
                        "address": order_address.strip(),
                        "note": order_note.strip(),
                    },
                    cart_items(cart),
                    total,
                )
                cart.clear()
                st.success(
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
    booking_name = st.text_input("Your name", key=f"booking-name-{selected_id}")
    booking_phone = st.text_input("Phone / WhatsApp", key=f"booking-phone-{selected_id}")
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
        key=f"booking-note-{selected_id}",
    )
    if st.button("Request table booking", type="primary", key=f"request-booking-{selected_id}"):
        errors = validate_booking(profile, booking_date, booking_time, int(booking_guests))
        if not booking_name.strip() or not booking_phone.strip():
            errors.insert(0, "Please add your name and phone/WhatsApp.")
        if errors:
            for error in errors:
                st.error(error)
        else:
            booking = create_booking(
                selected_id,
                profile.get("name", selected_id),
                {"name": booking_name.strip(), "phone": booking_phone.strip()},
                booking_date.isoformat(),
                booking_time.strftime("%I:%M %p"),
                int(booking_guests),
                booking_note.strip(),
            )
            st.success(
                f"Table booking request sent. Your booking ID is **{booking['id']}** "
                f"for {booking_date.strftime('%d %b %Y')} at {booking_time.strftime('%I:%M %p')} "
                f"for {int(booking_guests)} guest(s). The restaurant will confirm it."
            )

# ---------------------------------------------------------------------------
# Admin panel
# ---------------------------------------------------------------------------
with admin_tab:
    users = load_users()
    current_user = st.session_state.get("admin_user")

    if not users:
        st.subheader("First-time setup: create the main admin")
        st.write(
            "This main (super) admin can manage every restaurant and create a "
            "separate login for each restaurant admin. Choose a strong password "
            "and do not share it in chat."
        )
        setup_username = st.text_input("Main admin username", key="setup-username")
        setup_password = st.text_input(
            "Main admin password (at least 8 characters)",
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
        login_password = st.text_input("Password", type="password", key="login-password")
        if st.button("Login", type="primary"):
            logged_in_user = authenticate(users, login_username, login_password)
            if logged_in_user:
                st.session_state.admin_user = logged_in_user
                st.rerun()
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
                    "New password (at least 8 characters)",
                    type="password",
                    key="change-new-password",
                )
                if st.button("Change password"):
                    try:
                        change_password(
                            users,
                            current_user["username"],
                            current_password,
                            new_password,
                        )
                        save_users(users)
                        st.success("Password changed.")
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
                            created = new_restaurant(data, new_name)
                            data["restaurants"].append(created)
                            save_data(data)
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
                        "Temporary password (at least 8 characters)",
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
                embed_code = f"""<script
  src="{embed_api_url}/widget.js"
  data-restaurant-id="{admin_restaurant_id}"
  data-api-url="{embed_api_url}"
  data-color="{embed_color}">
</script>"""
                st.code(embed_code, language="html")
                st.caption(
                    "No API key goes in this code. Groq/Gemini keys stay only "
                    "in backend environment variables / deployment secrets."
                )

            st.subheader("Orders and table bookings")
            st.caption(
                "Only this restaurant's requests are shown here. Customer details "
                "stay in private local files and are never pushed to GitHub."
            )
            orders = list_orders(admin_restaurant_id)
            bookings = list_bookings(admin_restaurant_id)
            order_column, booking_column = st.columns(2)
            with order_column:
                st.markdown(f"#### 🛒 Orders ({len(orders)})")
                if not orders:
                    st.info("No order requests yet.")
                for order in orders[:20]:
                    customer = order.get("customer", {})
                    with st.expander(
                        f"{order.get('id')} • {order.get('status')} • {format_money(float(order.get('total') or 0))}"
                    ):
                        st.write(
                            f"**{customer.get('name', '')}** • {customer.get('phone', '')} • "
                            f"{customer.get('order_type', '')}"
                        )
                        if customer.get("address"):
                            st.write(f"Address: {customer['address']}")
                        if customer.get("note"):
                            st.write(f"Note: {customer['note']}")
                        for item in order.get("items", []):
                            st.write(
                                f"- {item.get('name')} ({item.get('variant')}) × "
                                f"{item.get('quantity')} — {format_money(float(item.get('line_total') or 0))}"
                            )
                        new_status = st.selectbox(
                            "Order status",
                            ORDER_STATUSES,
                            index=ORDER_STATUSES.index(order.get("status", "New"))
                            if order.get("status", "New") in ORDER_STATUSES else 0,
                            key=f"order-status-{order.get('id')}",
                        )
                        if st.button("Update order status", key=f"update-order-{order.get('id')}"):
                            update_status(order["id"], new_status, ORDERS_FILE)
                            st.success("Order status updated.")
                            st.rerun()
            with booking_column:
                st.markdown(f"#### 📅 Table bookings ({len(bookings)})")
                if not bookings:
                    st.info("No table booking requests yet.")
                for booking in bookings[:20]:
                    customer = booking.get("customer", {})
                    with st.expander(
                        f"{booking.get('id')} • {booking.get('status')} • "
                        f"{booking.get('date')} {booking.get('time')}"
                    ):
                        st.write(
                            f"**{customer.get('name', '')}** • {customer.get('phone', '')} • "
                            f"{booking.get('guests')} guest(s)"
                        )
                        if booking.get("note"):
                            st.write(f"Note: {booking['note']}")
                        new_status = st.selectbox(
                            "Booking status",
                            BOOKING_STATUSES,
                            index=BOOKING_STATUSES.index(booking.get("status", "New"))
                            if booking.get("status", "New") in BOOKING_STATUSES else 0,
                            key=f"booking-status-{booking.get('id')}",
                        )
                        if st.button("Update booking status", key=f"update-booking-{booking.get('id')}"):
                            update_status(booking["id"], new_status, BOOKINGS_FILE)
                            st.success("Booking status updated.")
                            st.rerun()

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
                            value=int(admin_profile.get("seating_capacity") or 0),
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
                else:
                    admin_restaurant["profile"] = edited_profile
                    admin_restaurant["menu"] = clean_records(edited_menu_frame, MENU_COLUMNS)
                    admin_restaurant["faqs"] = clean_records(edited_faq_frame, FAQ_COLUMNS)
                    save_data(data)
                    st.success(
                        "Saved. Go to Customer Chat and ask a question — "
                        "the chatbot will now use the updated details."
                    )
                    st.rerun()

            backup_data = data if is_super_admin else {"restaurants": [admin_restaurant]}
            st.download_button(
                "⬇️ Download data backup (JSON)",
                data=json.dumps(backup_data, indent=2, ensure_ascii=False),
                file_name="restaurants-backup.json",
                mime="application/json",
            )
            st.caption(
                "Note: on free Streamlit Cloud, saved files can reset when the app restarts. "
                "A real database will be added before real restaurants use this."
            )
