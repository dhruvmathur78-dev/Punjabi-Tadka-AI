# Restaurant AI — Update 3 Report

Date: 19 December 2026  
Status: **Checked and approved by Dhruv on 19 December 2026 for GitHub update. NOT deployed yet. API key still to be added later.**

Update 3 was built after Dhruv said: “Start Update 3 — order cart and table booking.”

## What I did

1. **Menu cards**
   - Menu is now dish cards instead of only a table.
   - Each card shows dish name, popular star, category, veg/non-veg, spice,
     description, price, and image when admin has added an image URL.
   - Half/Full dishes have a size selector. Quantity selector and
     **Add to cart** button are on every orderable card.
   - Search and category filter still work. For speed, first 24 matching
     dishes are shown with a note to search/filter for more.
   - MRP / unpriced items, like Mineral Water and Cold Drink, cannot be
     added to cart because their price is not fixed in the menu.

2. **Order cart**
   - Separate cart for each restaurant, kept in the customer's browser session.
   - Cart count and total show in sidebar and Menu tab.
   - Order tab lets customer change quantity, remove items, clear cart,
     and see total.
   - Example total checked: 2 × Chur Chur Naan + Full Paneer Butter Masala
     + Half Paneer Butter Masala = ₹626.
   - No tax or delivery charge is invented. App clearly says restaurant
     confirms taxes, delivery charge, and final order. No online payment.

3. **Chat add-to-cart**
   - Customer can say: “Add 2 Chur Chur Naan to cart” or
     “Add full Paneer Butter Masala to cart”.
   - “Show cart” / “Mera cart” shows cart items and total in chat.
   - “Table book karna hai” guides customer to Book Table tab.

4. **Order request form**
   - Name, phone/WhatsApp, order type (Pickup / Home delivery / Dine-in),
     delivery address when needed, and optional note.
   - Customer receives an order ID like `ORD-...`.
   - If home delivery is not marked available by admin, customer sees a
     warning that restaurant may confirm or decline.

5. **Table booking form**
   - New **Book Table** tab with name, phone/WhatsApp, date, time, guests,
     and optional note.
   - Checks: date is not past, guests are within seating capacity when set,
     and time is within opening/closing time when those times are readable.
   - Customer receives a booking ID like `TBL-...`.
   - Booking is a request; restaurant confirms it.

6. **Admin orders/bookings**
   - Admin Panel now shows **Orders and table bookings** for only that
     admin's restaurant. Main admin sees the selected restaurant.
   - Order status can be changed: New → Confirmed → Preparing → Ready →
     Completed / Cancelled.
   - Booking status can be changed: New → Confirmed → Completed / Cancelled.
   - Separate restaurant admin login rule from Update 1 still applies.

7. **Mobile design**
   - Rounded cards/buttons, better small-screen padding, full-width buttons
     on mobile, and 5 clear tabs: Chat, Menu, Order, Book Table, Admin Panel.

## What I used

- Python, Streamlit, Pandas, JSON (same project stack)
- New pure logic file `restaurant_ai/orders.py` for cart, chat add parsing,
  and booking validation, reusable later for website widget/API
- New private records file `restaurant_ai/records.py` for orders/bookings
- No new package and no API key needed for Update 3

## Privacy / safety

- Orders/bookings contain customer name, phone, and address, so they are
  saved only in local private files:
  - `data/orders.json`
  - `data/bookings.json`
- Both files are added to `.gitignore` and must never be pushed to GitHub.
- Cart is only in browser session until customer places an order request.
- Demo delivery/table-booking FAQ answers were updated to point customers
  to the new Order and Book Table tabs.

## Files changed/added in Update 3

- `restaurant_ai/orders.py` — new cart/booking logic
- `restaurant_ai/records.py` — new private order/booking records
- `main.py` — menu cards, Order tab, Book Table tab, chat cart actions,
  admin orders/bookings, mobile CSS
- `restaurant_ai/storage.py` and `data/restaurants.json` — updated demo FAQs
- `.gitignore` — orders/bookings private files excluded
- `tests/test_update3.py` — new Update 3 tests
- `README.md` — Update 3 documentation
- `REPORT_UPDATE_3.md` — this report

## Tests I ran

- **27 automated tests passed** in total.
- New tests cover: Half/Full cart total, quantity remove, MRP item blocked,
  chat add request with quantity and Full variant, normal menu question not
  treated as order, order record create/filter/status, booking validation,
  and booking record create/filter.
- Streamlit AppTest passed: **5 tabs**, 24 Add to cart buttons on first menu
  view, no exception.
- AppTest clicked “Add 2 Chur Chur Naan to cart” and verified cart contains
  Chur Chur Naan × 2 at ₹99 each.
- No `data/orders.json` or `data/bookings.json` test customer file was left
  in the project package.

## How Dhruv can check

Run locally:

```bash
pip install -r requirements.txt
streamlit run main.py
```

Check these flows:

1. Menu tab → choose Kulcha → add Punjabi Special Amritsari Kulcha.
2. Chat tab → “Add 2 Chur Chur Naan to cart” → “Show cart”.
3. Order tab → change quantity → place a test order request.
4. Book Table tab → request a table for tomorrow evening.
5. Admin Panel → login → see the test order/booking and change status.

Use test name/phone only while checking. Real customer files stay local and
gitignored.

## Limits / things to know

1. **No online payment** yet. This is an order/booking request system;
   restaurant confirms manually.
2. No automatic WhatsApp/SMS/email notification yet. Admin must open the
   Admin Panel to see new requests. Notifications can be a later update.
3. On free Streamlit Cloud, local JSON order/booking/admin files can reset
   when app restarts. A real database is needed before real restaurants
   depend on this for daily orders.
4. Dish images show only when admin adds image URLs. Punjabi Tadka demo
   cards currently use clean text cards without invented food photos.
5. API key is still not added, as Dhruv decided. Local chat, cart, order,
   and booking work without it.

## Next step

Please check this report. Tell me:

- **OK** — then I will update GitHub with Update 3, without API key and
  without customer order/booking files; or
- what to change first.

Next planned update after that is Update 4: backend API + website embed widget.
