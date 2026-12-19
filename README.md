# 🍽️ Restaurant AI

Restaurant AI is a chatbot that **any restaurant or cafe** can use. The admin
adds the restaurant details, menu, popular dishes, and FAQs; customers ask
questions and get answers from that restaurant's own data.

Punjabi Tadka is included as the demo restaurant.

## Update 1 — Foundation

- General restaurant/cafe data structure (not fixed to one restaurant)
- Separate admin login for each restaurant, plus one main (super) admin
- Admin Panel: profile, opening/closing time, address, location link,
  parking, delivery, table booking, menu table, popular dishes, FAQs
- Add a new restaurant/cafe from the Admin Panel
- Standalone customer chat + menu page
- Chat answers from admin data only — no API key needed in this update
- Chat brain (`restaurant_ai/chat_engine.py`) is separate from the Streamlit
  screen, so the same brain can power a website widget later

## Run locally

```bash
pip install -r requirements.txt
streamlit run main.py
```

## Admin logins

The first time the app runs, the Admin Panel asks you to create the **main
(super) admin**. The main admin can manage every restaurant and create a
**separate login for each restaurant admin**.

- A restaurant admin can edit only their own restaurant.
- The main admin can edit all restaurants and create new restaurants/logins.
- Passwords are stored only as salted PBKDF2 hashes in
  `data/admin_users.json`.
- `data/admin_users.json` is in `.gitignore` and must never be committed to
  GitHub or shared.
- Before real restaurants use this, move users/data to a proper database and
  auth service, because free Streamlit Cloud file storage can reset.

## Project structure

```text
Restaurant-AI/
├── main.py                        # Streamlit app: chat, menu, admin panel
├── restaurant_ai/
│   ├── auth.py                    # Separate admin logins + permissions
│   ├── chat_engine.py             # Chat brain (reusable for website widget)
│   └── storage.py                 # JSON load/save + demo restaurant
├── data/
│   ├── restaurants.json           # Restaurant profiles, menus, FAQs
│   └── admin_users.json           # Local only, gitignored, password hashes
├── tests/
│   ├── test_restaurant_ai.py
│   └── test_auth.py
└── requirements.txt
```

## Coming next

- Update 2: smarter chat (filters, recommendations, Hindi/Hinglish, free LLM API)
- Update 3: order cart, table booking, menu cards
- Update 4: embeddable website widget + backend API
- Update 5: free deployment, screenshots, live demo

## Author

**Dhruv Mathur** — MCA Student | AI & Python Developer  
GitHub: https://github.com/dhruvmathur78-dev
