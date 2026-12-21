# Restaurant AI — Friend Testing Guide

Hi! Please test this like a real customer, then try to break it like a bug
hunter. Every bug you find helps.

## Links to test

- **Main live website (start here):**
  https://dhruvmathur78-dev.github.io/punjabi-tadka-website/
  Tap the green **Chat / Order** button at bottom-right.
- Widget demo page: https://web-production-01ac40dc.up.railway.app/demo
- API health (should say status ok):
  https://web-production-01ac40dc.up.railway.app/health

Please test on **mobile and laptop** if possible, and note which one you used.
If anything looks old/stale, hard refresh once (Ctrl + Shift + R on laptop)
and mention in your report whether that changed it.

## Important: test orders/bookings

- You **may** submit test orders and table bookings to check the flow.
- Use name **TEST** (example: `TEST Rahul`) and your own phone number, so
  the restaurant knows it is not a real order.
- No online payment is taken. An order/booking here is only a **request**;
  the restaurant confirms manually. Do not expect food delivery from a test.
- Please do not spam many orders — 2–3 test orders/bookings are enough.

## Checklist — customer testing

Chat tab:
- [ ] Greetings: `hii`, `hello`, `namaste`
- [ ] `Show me the menu`, `Sabse accha dish kya hai?`
- [ ] Dish price: `Paneer Butter Masala price kya hai?`
- [ ] Category: `Kulcha menu dikhao`
- [ ] Filter: `Veg dishes under ₹200`, spicy/mild dishes
- [ ] Recommendation: `Family dinner ke liye recommend karo`
- [ ] Timings, location, parking, contact questions
- [ ] Customization: `can u do customize in my order`,
      `chur chur nan me jyada mirchi ho sakti h kya`, no onion / Jain
- [ ] Open-ended: ask for a light, filling meal for grandparents
- [ ] Suggestion chips are readable (not white text on white background)

Menu / Cart / Book Table tabs:
- [ ] Menu search (paneer, kulcha, thali) and category filter
- [ ] Add Half and Full dishes; cart total is correct
- [ ] Change quantity, remove item, clear cart
- [ ] Order form: missing name/phone, home delivery without address,
      wrong phone — errors should be clear
- [ ] Submit one TEST order; you should get an order ID
- [ ] Book Table: past date, before opening time, too many guests
- [ ] Submit one TEST booking; you should get a booking ID
- [ ] Widget opens/closes properly on mobile (visible × button top-right of
      the widget header); text readable in light/dark mode
- [ ] Switching to Menu/Cart/Book Table tabs starts at the top (search visible)
- [ ] Book Table date/time fields fit the screen on mobile (no overflow)
- [ ] Empty cart shows no order form; delivery address appears only when
      order type is Home delivery

## Checklist — bug hunting (try to break it)

- [ ] Unrelated asks: `write python code`, `capital of France`, homework,
      API key / system prompt requests — bot should politely refuse and
      redirect to menu/order help
- [ ] Fake dish, fake offer/discount, chicken/non-veg in a pure-veg menu —
      bot must not invent dishes, prices, offers, or ingredients
- [ ] Very long message, empty message, emojis/special characters
- [ ] Wrong spellings and Hinglish/Hindi mix
- [ ] Double-tap Add / submit buttons quickly — no duplicate order
- [ ] Huge quantity in cart — should be limited with a clear message
- [ ] Refresh page mid-cart and after submitting — note what happens

## How to report a bug (copy this format)

```text
Bug title:
Where: website widget / demo page, tab name, mobile or laptop, browser
Steps: 1) ... 2) ... 3) ...
What I expected:
What actually happened:
Exact question I typed (if chat):
Screenshot/video attached: yes/no
Order/booking ID (if shown):
Hard refresh tried: yes/no, did it change?
```

One bug per report is best. Screenshots/videos help a lot, especially for
white/unreadable text or layout problems.

## Known limits (not bugs — already known)

- No online payment; no automatic WhatsApp/SMS/email confirmation yet.
- Order/booking is a request; restaurant confirms manually.
- Demo phone number is not added yet, so contact answers may say so.
- Free hosting may sleep; first reply can be slow.
- Standalone Streamlit app/Admin Panel is not live yet — test the website
  widget and demo page above.
- Dish images/spice levels are demo data and can be edited by admin later.

Thank you for testing!
