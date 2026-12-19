# Restaurant AI — Update 4 Report

Date: 19 December 2026  
Status: **Approved by Dhruv on 19 December 2026 to proceed with Update 4. Deployment and Punjabi Tadka website connection will happen after all updates. API key still to be added later.**

Update 4 was built after Dhruv said: “Start Update 4 — website embed widget.”

## Main result

Restaurant AI can now work in both ways Dhruv wanted:

1. **Standalone** — Streamlit app link/QR code, without a restaurant website.
2. **Embedded in any website** — paste one script tag; restaurant ID decides
   which restaurant's menu, chat, order, and booking data is used.

## What I did

1. **Backend API**
   - New FastAPI backend in `api.py`.
   - Public endpoints:
     - `GET /api/restaurants/{restaurant_id}` — profile, menu, FAQs
     - `POST /api/restaurants/{restaurant_id}/chat` — smart chat
     - `POST /api/restaurants/{restaurant_id}/orders` — order request
     - `POST /api/restaurants/{restaurant_id}/bookings` — table booking
     - `GET /widget.js` — widget JavaScript
     - `GET /demo` — demo restaurant website with widget
     - `GET /docs` — automatic API documentation
   - Unknown restaurant ID returns a clear 404 error.
   - Basic public rate limiting is included.

2. **Website widget**
   - New `widget/restaurant-ai-widget.js`, plain JavaScript with no framework,
     so it can work on normal HTML, WordPress, React, or other websites.
   - Floating **Chat / Order** button opens a mobile-friendly panel.
   - Widget tabs: **Chat, Menu, Cart, Book Table**.
   - Chat has suggestion chips and Hindi/Hinglish smart answers from the API.
   - Menu has search, popular dishes first, Half/Full variant choice, Add.
   - Cart has quantity +/-, remove, total, and order-request form.
   - Book Table form sends booking request with date/time/guests.
   - Widget colour can be changed with `data-color`.

3. **Embed code**
   - Restaurant website only needs this before `</body>`:

     ```html
     <script
       src="https://YOUR-API-DOMAIN/widget.js"
       data-restaurant-id="punjabi-tadka"
       data-api-url="https://YOUR-API-DOMAIN"
       data-color="#1B5E20">
     </script>
     ```

   - For another restaurant/cafe, only `data-restaurant-id` changes.
   - Admin Panel now has a **Website widget embed code** generator with API
     URL and colour picker for the logged-in restaurant.

4. **Demo website**
   - New `examples/embed-demo.html`.
   - When API is running locally, open `http://localhost:8000/demo` to see a
     simple restaurant website with the widget working on it.

## Security / correctness

- No Groq/Gemini API key is placed in widget JavaScript or restaurant website.
  Keys stay only in backend environment variables/deployment secrets.
- Public API returns only profile/menu/FAQ data. Admin users, passwords,
  API keys, and other restaurants' orders/bookings are never returned.
- Order prices are **recalculated on the server** from the restaurant menu.
  If a browser sends a fake price, it is ignored.
- Unknown dishes and MRP/unpriced dishes are rejected for online cart.
- Booking date/time/guests are validated again on the server.
- Customer order/booking files remain private and gitignored.
- CORS is open by default so widget can work on any website during testing.
  In production, `ALLOWED_ORIGINS` should be set to known restaurant domains.

## What I used

- FastAPI + Uvicorn for backend API (`requirements-api.txt` kept separate so
  Streamlit standalone deployment stays light)
- Plain JavaScript/CSS for widget, no frontend framework/build step
- Existing Restaurant AI chat engine, order logic, booking validation, and
  private records modules reused without duplication
- Pydantic request validation through FastAPI

## How to run/check locally

Terminal 1 — API + demo website:

```bash
pip install -r requirements-api.txt
uvicorn api:app --reload --port 8000
```

Then open:

- Demo website: http://localhost:8000/demo
- API docs: http://localhost:8000/docs
- Punjabi Tadka data: http://localhost:8000/api/restaurants/punjabi-tadka

Terminal 2 — standalone app/admin:

```bash
pip install -r requirements.txt
streamlit run main.py
```

Check widget chat, menu search, add Paneer Butter Masala Full to cart,
place a test order, request a table, then login to Admin Panel and see the
order/booking. Use test name/phone only.

## Files changed/added in Update 4

- `api.py` — new FastAPI backend
- `restaurant_ai/api_service.py` — new public API logic/security checks
- `widget/restaurant-ai-widget.js` — new embeddable widget
- `examples/embed-demo.html` — new demo website
- `requirements-api.txt` — new FastAPI/Uvicorn dependencies
- `main.py` — Admin Panel embed-code generator and updated Restaurant ID note
- `tests/test_update4.py` — new Update 4 tests
- `README.md` — Update 4 run/embed/API documentation
- `REPORT_UPDATE_4.md` — this report

## Tests I ran

- **34 automated tests passed** in total.
- New tests cover: public restaurant data with Half/Full variants, no admin
  data in public response, unknown restaurant 404, API chat Hinglish answer,
  server-side order price recalculation ignoring fake browser price, unknown
  and MRP dish rejection, booking validation, and widget/demo embed contract
  with no API key names in widget.
- JavaScript syntax check passed with `node --check`.
- FastAPI TestClient passed:
  - `GET /` 200
  - `GET /api/restaurants/punjabi-tadka` 200
  - `POST /api/restaurants/punjabi-tadka/chat` 200 with popular-dish answer
  - `GET /widget.js` 200
  - `GET /demo` 200
  - unknown restaurant 404
- Streamlit AppTest still passed with 5 tabs and no exception.
- No test order/booking/customer file was left in the package.

## Limits / things to know

1. API and Streamlit app are two services. For live use, API needs its own
   free hosting, for example Render/Railway/Hugging Face, while Streamlit
   app can stay on Streamlit Cloud. This is part of Update 5 deployment.
2. Local JSON storage still needs a real database before many real
   restaurants depend on daily orders/bookings, because free hosting files
   can reset on restart and Streamlit/API may not share the same disk.
3. Admin login is still in Streamlit app. Website widget is customer-only;
   it cannot edit menu or see orders.
4. No online payment or automatic WhatsApp/SMS/email notification yet.
5. API key is still not added, as Dhruv decided. Local smart chat works in
   widget without it; open-ended LLM answers will start after key is added
   in backend deployment secrets.

## Next step

Please check this report. Tell me:

- **OK** — then I will update GitHub with Update 4, without API key and
  without customer files; or
- what to change first.

Next planned update is Update 5: deploy standalone app + API/widget demo,
add screenshots/README polish, then update resume project line.
