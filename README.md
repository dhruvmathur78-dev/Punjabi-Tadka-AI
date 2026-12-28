# 🍽️ Restaurant AI

Restaurant AI is a chatbot that **any restaurant or cafe** can use. The admin
adds the restaurant details, menu, popular dishes, and FAQs; customers ask
questions and get answers from that restaurant's own data.

Punjabi Tadka is included as the demo restaurant with a full 141-item menu.

![Restaurant AI preview](screenshots/restaurant-ai-preview.svg)

## Features

- Standalone Streamlit app: chat, menu cards, order cart, table booking
- Embeddable website widget: one script tag with restaurant ID
- Separate admin login for each restaurant + main admin
- Hindi/Hinglish smart chat, filters, and dish recommendations
- Local answers first; Groq free API primary and Gemini backup for
  open-ended questions, with safe fallback
- FastAPI backend with server-side order price calculation
- Private order/booking records, never committed to GitHub
- **Update 7 self-service (local, not live yet):** a new restaurant signs up
  itself at `/owner`, fills details/timing/menu/FAQs/domain, adds its own
  Groq/Gemini API key (encrypted, never shown), and gets a one-line embed
  code; its registered domain is auto-allowed for its widget only. Dhruv's
  main admin panel lists all restaurants and can switch any off; each owner
  sees only their own restaurant. See REPORT_UPDATE_7.md.

## Deployment

- Live Punjabi Tadka website + widget: https://dhruvmathur78-dev.github.io/punjabi-tadka-website/
- Live API/widget demo: https://web-production-01ac40dc.up.railway.app/demo
  (Railway Trial/Free)
- Friend/company testing checklist: **[FRIEND_TESTING_GUIDE.md](FRIEND_TESTING_GUIDE.md)**
Streamlit standalone deployment is not live yet. See
**[DEPLOYMENT.md](DEPLOYMENT.md)**; note Render asked for card verification
for this account, so Railway was used instead. API keys belong only in host
secrets/variables, never in GitHub or chat.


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

## Update 4 — Backend API and website embed widget

Restaurant AI can now work in two ways:

1. **Standalone** — Streamlit app link/QR code, no restaurant website needed.
2. **Embedded in any website** — one script tag with the restaurant ID.

### Run the API locally

```bash
pip install -r requirements-api.txt
uvicorn api:app --reload --port 8000
```

- API docs: disabled by default; local dev only with `ENABLE_API_DOCS=1` → http://localhost:8000/docs
- Widget demo website: http://localhost:8000/demo
- Widget JavaScript: http://localhost:8000/widget.js

### Embed code for a restaurant website

Paste before `</body>` and change only `data-restaurant-id`:

```html
<script
  src="https://YOUR-API-DOMAIN/widget.js"
  data-restaurant-id="punjabi-tadka"
  data-api-url="https://YOUR-API-DOMAIN"
  data-color="#1B5E20">
</script>
```

The widget has Chat, Menu search, Cart/order request, and Book Table.
Admin Panel also generates this code for the logged-in restaurant.

### Public API endpoints

- `GET /api/restaurants/{restaurant_id}` — public profile/menu/FAQs
- `POST /api/restaurants/{restaurant_id}/chat` — smart chat answer
- `POST /api/restaurants/{restaurant_id}/orders` — order request;
  prices are recalculated on the server from the menu
- `POST /api/restaurants/{restaurant_id}/bookings` — table booking request
- `GET /widget.js` — embeddable widget
- `GET /demo` — demo restaurant website with widget

No Groq/Gemini key is sent to the browser. Keys stay in backend environment
variables. CORS never defaults to `*`: the default allow-list is
`https://dhruvmathur78-dev.github.io` plus localhost dev origins, and every
new restaurant website origin must be added to `ALLOWED_ORIGINS` on the API
host or its widget will be blocked. See `SECURITY.md`.

## Update 5 — Deployment preparation

- `render.yaml` for one-click Render free API deployment
- `Procfile` and `Dockerfile` for other API hosts
- `.streamlit/config.toml` green theme for standalone app
- GitHub Actions test workflow
- `DEPLOYMENT.md` step-by-step live deployment + website connection guide
- Preview image in `screenshots/restaurant-ai-preview.svg`
- Resume-ready project description below

### Resume project line

**Restaurant AI — Multi-Restaurant Chatbot Platform**  
Built a standalone + website-embeddable AI assistant for restaurants/cafes
using Python, Streamlit, FastAPI, and JavaScript, with separate admin logins,
141-item demo menu, Hindi/Hinglish smart chat, order cart, table booking,
Groq/Gemini free-API fallback, and a one-script-tag website widget.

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
├── api.py                         # FastAPI backend for website widget
├── requirements-api.txt           # FastAPI/Uvicorn dependencies
├── widget/restaurant-ai-widget.js # Embeddable website widget
├── examples/embed-demo.html       # Demo website with widget
├── restaurant_ai/
│   ├── auth.py                    # Separate admin logins + permissions
│   ├── chat_engine.py             # Smart local chat brain
│   ├── demo_menu.py               # Punjabi Tadka 141-item demo menu
│   ├── llm.py                     # Groq primary / Gemini backup free API layer
│   ├── orders.py                  # Cart + booking validation logic
│   ├── records.py                 # Private order/booking records
│   ├── api_service.py             # Public API logic + server price checks
│   └── storage.py                 # JSON load/save + demo restaurant
├── data/
│   ├── restaurants.json           # Restaurant profiles, menus, FAQs
│   └── admin_users.json           # Local only, gitignored, password hashes
├── tests/
│   ├── test_restaurant_ai.py
│   ├── test_auth.py
│   ├── test_update2.py
│   ├── test_update3.py
│   ├── test_update4.py
│   ├── test_update6.py
│   ├── test_bug_hunt.py
│   └── test_bug_hunt_round2.py
└── requirements.txt
```

## Status

- Updates 1-6: foundation, smart chat, cart/booking, widget/API, deployment,
  greetings/customization/Groq fixes
- Bug-hunt rounds 1-2: 31 grouped bugs fixed and deployed live on
  21 December 2026 (see `REPORT_BUG_HUNT.md`); final-finish polish is local
  until the owner approves the next push
- Next production step: real database, notifications, and payment integration

## Author

**Dhruv Mathur** — MCA Student | AI & Python Developer  
GitHub: https://github.com/dhruvmathur78-dev
