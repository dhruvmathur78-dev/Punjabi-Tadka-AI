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

## Update 2 — Smart chat with free API

- Full Punjabi Tadka demo menu from menu photos: **141 items in 20 categories**,
  including Half/Full prices where printed
- Smart local answers first (free, no API use): menu categories, veg/non-veg,
  price, spice, category filters, popular dishes, and recommendations
- Hindi and Hinglish questions, e.g. `Sabse accha dish kya hai?`,
  `Kulcha menu dikhao`, `Family dinner ke liye recommend karo`
- Menu page search + category filter; chat suggestion buttons and answer cache
- Free LLM only for open-ended questions local data cannot answer:
  **Groq primary, Gemini backup**, with a strict prompt to answer only from
  the restaurant's admin data
- Safe fallback if no key is configured or the free API limit is finished

### Free API setup

Create a free Groq key at https://console.groq.com/keys and add it to local
`.env` or Streamlit Secrets. Never commit it to GitHub or share it in chat.
See `.env.example` for variable names.

```toml
GROQ_API_KEY = "your-key"
GROQ_MODEL = "openai/gpt-oss-20b"
# Optional backup:
GEMINI_API_KEY = "your-key"
GEMINI_MODEL = "gemini-2.5-flash"
```

Without any key, local menu/FAQ/filter/recommendation answers still work.

## Update 3 — Order cart and table booking

- Menu dish cards with search/category, Half/Full size choice, quantity,
  and **Add to cart** (image shown when admin adds an image URL)
- Order cart per restaurant with quantity edit, remove, clear, and total
- Chat can add dishes: `Add 2 Chur Chur Naan to cart`, `Show cart`
- Order request form: name, phone/WhatsApp, pickup/home delivery/dine-in,
  delivery address and note; customer receives an order ID
- Table booking form: name, phone, date, time, guests and note, with
  opening-time and seating-capacity checks; customer receives a booking ID
- Admin Panel shows only that restaurant's orders/bookings and can update
  their status
- Customer order/booking records are private local JSON files
  (`data/orders.json`, `data/bookings.json`), gitignored and never pushed
- No online payment is taken; restaurant confirms taxes/delivery/final order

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
├── main.py                        # Streamlit app: chat, menu, order, booking, admin
├── .env.example                   # API key variable names (no real keys)
├── restaurant_ai/
│   ├── auth.py                    # Separate admin logins + permissions
│   ├── chat_engine.py             # Smart local chat brain
│   ├── demo_menu.py               # Punjabi Tadka 141-item demo menu
│   ├── llm.py                     # Groq primary / Gemini backup free API layer
│   ├── orders.py                  # Cart + booking validation logic
│   ├── records.py                 # Private order/booking records
│   └── storage.py                 # JSON load/save + demo restaurant
├── data/
│   ├── restaurants.json           # Restaurant profiles, menus, FAQs
│   └── admin_users.json           # Local only, gitignored, password hashes
├── tests/
│   ├── test_restaurant_ai.py
│   ├── test_auth.py
│   ├── test_update2.py
│   └── test_update3.py
└── requirements.txt
```

## Coming next

- Update 3: order cart, table booking, menu cards
- Update 4: embeddable website widget + backend API
- Update 5: free deployment, screenshots, live demo

## Author

**Dhruv Mathur** — MCA Student | AI & Python Developer  
GitHub: https://github.com/dhruvmathur78-dev
