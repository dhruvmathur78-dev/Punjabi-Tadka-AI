# Restaurant AI — Update 1 Report

Date: 19 December 2026  
Status: **Ready for Dhruv to check. NOT updated on GitHub. NOT deployed.**

## Revision on Dhruv's request — separate admin login for each restaurant

Dhruv asked for a separate admin login for each restaurant, so Update 1 was
revised before any GitHub update:

- First run creates one **main (super) admin** for Dhruv.
- Main admin can manage all restaurants, create new restaurants, and create a
  separate username/password login for each restaurant admin.
- Each **restaurant admin is locked to one restaurant ID** and can edit only
  that restaurant, even if the customer sidebar shows another restaurant.
- Restaurant admins cannot create restaurants or other admin logins.
- Every admin can change their own password and log out.
- Passwords are stored only as salted PBKDF2-HMAC-SHA256 hashes in
  `data/admin_users.json`, which is gitignored and must never be committed.
- Backup download is scoped: main admin gets all data; a restaurant admin
  gets only their own restaurant.
- New file: `restaurant_ai/auth.py`; new tests: `tests/test_auth.py`.
- Tests now: **13 passed**, including separate logins, own-restaurant-only
  permission, main-admin-all-restaurants permission, wrong password,
  duplicate username, hashed passwords, and password change.
- Streamlit role UI test passed: restaurant admin does not see create
  restaurant/login buttons; main admin does.

Still not updated on GitHub and not deployed, pending Dhruv's OK.

## What I did

Changed the idea from one fixed Punjabi Tadka chatbot into a general
**Restaurant AI foundation** that any restaurant or cafe can use.

1. **General restaurant data**
   - Every restaurant/cafe has its own ID, profile, menu, and FAQs.
   - Punjabi Tadka is now the demo restaurant (`punjabi-tadka`).
   - A new restaurant/cafe can be created from the Admin Panel.

2. **Admin Panel**
   - Edit name, tagline, type, and description.
   - Edit opening time and closing time.
   - Edit address, location/Google Maps link, phone/WhatsApp, and email.
   - Edit rating and seating capacity.
   - Turn parking, home delivery, and table booking on/off, with details.
   - Edit the full menu table: dish, category, price, veg/non-veg, spice
     level, popular/most-preferred, available, description, image URL.
   - Edit FAQs with question, answer, and matching keywords.
   - Save all changes and download a JSON data backup.
   - Separate login for each restaurant admin, plus one main (super) admin.

3. **Customer side (standalone, no website needed)**
   - Choose a restaurant/cafe.
   - Chat tab with suggested question buttons and chat history.
   - Menu tab showing available dishes.
   - Answers use only that restaurant's admin data. Unknown information is
     not invented.

4. **Prepared for website embed later**
   - The chat brain is separate from the Streamlit screen.
   - Each restaurant already has an ID, which the future website widget will use.

## What I used

- Python
- Streamlit for the standalone app and Admin Panel
- Pandas for the editable menu/FAQ tables
- JSON for Update 1 data storage
- Python `unittest` for tests
- No API key in Update 1, so this version costs nothing to run

LangChain/OpenAI are not used in Update 1. In Update 2, simple questions will
still answer from data first, and only open-ended questions will use the free
LLM API we choose (Groq recommended).

## How it works

```text
Admin Panel
    -> saves restaurant profile + menu + FAQs
    -> data/restaurants.json
    -> restaurant_ai/chat_engine.py reads only that restaurant's data
    -> Customer Chat answers
```

Later, the same chat engine can sit behind a backend API for the website
widget, so we do not build the brain twice.

## Files created for Update 1

- `main.py` — Streamlit app: Customer Chat, Menu, Admin Panel
- `restaurant_ai/auth.py` — separate admin logins, roles, password hashing
- `restaurant_ai/chat_engine.py` — reusable chat brain
- `restaurant_ai/storage.py` — JSON load/save, demo data, new restaurant creation
- `restaurant_ai/__init__.py`
- `data/restaurants.json` — Punjabi Tadka demo data in the new format
- `tests/test_restaurant_ai.py` — chat/storage tests
- `tests/test_auth.py` — separate-login and permission tests
- `requirements.txt` — Streamlit + Pandas only
- `README.md` — new Restaurant AI README
- `.gitignore` — keeps `.env`, secrets, venv, and cache out of GitHub
- `REPORT_UPDATE_1.md` — this report

When you approve the GitHub update, I will update the existing
Punjabi-Tadka-AI repository with these files and keep its history/assets
unless you tell me to remove something. I will not push anything before
your OK.

## Tests I ran

- 13 automated unit tests passed:
  - Punjabi Tadka demo data is correct
  - Timings, location, parking, popular dish, and dish price answers
  - Veg + price filter, e.g. “veg dishes under 150”
  - Unknown question does not invent an answer
  - Changing closing time in admin data changes the chatbot answer
  - New restaurant gets a unique ID
  - Save/load JSON round trip
- Streamlit app test passed: 3 tabs, 1 chat input, 2 data editors, no exception.
- Local Streamlit server health check returned `ok`.

Sample answers checked:

- “What are your timings?” → opens 11:00 AM, closes 11:00 PM
- “Which dish is most popular?” → Paneer Tikka, Paneer Butter Masala,
  Chur Chur Naan, Amritsari Chole Kulche
- “Show veg dishes under 150” → Tomato Soup and Burger
- “Do you have a swimming pool?” → says it does not have that information

## How you can check it

On a computer:

```bash
pip install -r requirements.txt
streamlit run main.py
```

Then check:

1. Customer Chat: ask about menu, timings, parking, popular dishes.
2. Admin Panel: change closing time or a dish price, click **Save all changes**.
3. Go back to Customer Chat and ask again. The answer should change.
4. Admin Panel: create a test cafe, add one dish and one FAQ, save, then
   select that cafe and ask about it.

## Limits / things to know

1. **Speciality prices are missing.** Your old menu had prices for Tomato Soup,
   Paneer Tikka, and Burger. Paneer Butter Masala, Chur Chur Naan, and
   Amritsari Chole Kulche were listed as specialities without prices, so I
   marked them popular and the bot says “price not added yet”. I did not
   invent prices. Please give me these prices, or add them in the Admin Panel.
2. **First run creates the main admin.** Choose a strong password and do not
   share it in chat. Restaurant admin temporary passwords should be shared
   privately and changed after first login.
3. **JSON storage is for Update 1.** On free Streamlit Cloud, saved files can
   reset when the app restarts. Before real restaurants use it, we need a
   database/auth service so restaurant data and admin logins persist safely.
4. **No LLM/Hindi/order cart/table-booking form yet.** Those are Updates 2–3.
5. **Website embed is not built yet.** That is Update 4; Update 1 prepares
   the restaurant ID and reusable chat brain for it.

## Next step

Please check this report and tell me:

- **OK** — then I will update GitHub, and after that we plan deployment; or
- what to change first.

After GitHub approval, Update 2 will be smart chat: better filters,
recommendations, Hindi/Hinglish, and the free API choice (Groq recommended).
