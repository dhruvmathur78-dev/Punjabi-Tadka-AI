"""Restaurant AI — standalone app (Update 1).

One app, two sides:
- Customer side: chat + menu for the selected restaurant/cafe.
- Admin side: the restaurant admin adds/edits profile, timings, menu table,
  popular dishes, and FAQs. The chatbot answers from that data only.

Punjabi Tadka is the demo restaurant. Any restaurant/cafe can be added.
"""

from __future__ import annotations

import hashlib
import json
import math
import os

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
    @media (max-width: 640px) {
        .block-container { padding-left: 1rem; padding-right: 1rem; }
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
        "This ID will be used in Update 4, when the chatbot is embedded "
        "inside a restaurant website."
    )
    st.caption(f"Smart AI: {llm_config().provider_label}")
    st.caption("Local menu/FAQ answers work even without an API key.")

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

chat_tab, menu_tab, admin_tab = st.tabs(["💬 Customer Chat", "🍛 Menu", "⚙️ Admin Panel"])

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
        "Kulcha menu dikhao",
        "Restaurant kab band hota hai?",
    ]
    for row_start in range(0, len(suggestions), 3):
        suggestion_columns = st.columns(3)
        for column, suggestion in zip(
            suggestion_columns, suggestions[row_start : row_start + 3]
        ):
            if column.button(suggestion, key=f"suggestion-{selected_id}-{suggestion}"):
                answer = cached_answer(restaurant, suggestion, history)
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
        answer = cached_answer(restaurant, question, history)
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
        menu_rows = [
            {
                "Dish": item.get("name", ""),
                "Category": item.get("category", ""),
                "Price": format_price(item),
                "Veg / Non-veg": "Veg" if item.get("veg", True) else "Non-veg",
                "Spice": item.get("spice_level", ""),
                "Popular": "⭐" if item.get("popular") else "",
                "Description": item.get("description", ""),
            }
            for item in available_menu
        ]
        st.dataframe(pd.DataFrame(menu_rows), width="stretch", hide_index=True)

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
