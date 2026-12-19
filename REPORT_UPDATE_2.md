# Restaurant AI — Update 2 Report

Date: 19 December 2026  
Status: **Checked and approved by Dhruv on 19 December 2026 for GitHub update. API key will be added later at deployment. NOT deployed yet.**

Update 2 was built after Dhruv said: “Start Update 2 — smart chat with free API.”
During the work, Dhruv also sent 7 Punjabi Tadka menu photos, so the full demo
menu from those photos is included in this update.

## What I did

1. **Full Punjabi Tadka demo menu**
   - Added **141 items in 20 categories** from the menu photos: soups,
     starters, street food, beverages, shakes, dessert, thali, sandwich,
     pizza, burger, salad, combo, kulcha, dal, paneer gravy, vegetable
     special, roti, raita, rice, and papad.
   - Half/Full prices are supported. Example: Paneer Butter Masala is
     Half ₹149 / Full ₹279.
   - The missing prices are now filled: Chur Chur Naan ₹99 and Punjabi
     Special Amritsari Kulcha ₹140.
   - Mineral Water / Cold Drink are shown as MRP, as printed.
   - Popular dishes marked: Paneer Tikka, Special Thali, Deluxe Thali,
     Chur Chur Naan combo, Punjabi Special Amritsari Kulcha, Paneer Butter
     Masala, Sarso ka Saag, and Chur Chur Naan. Admin can change these.

2. **Smart local chat (free, no API use)**
   - Menu question shows category summary instead of dumping 141 dishes.
   - Category questions: “Kulcha menu dikhao”, “Show starters”, “Paneer dishes”.
   - Filters together: veg/non-veg, price under/between, spice level,
     category, popular, cheapest.
   - Recommendations: family dinner, lunch, starter/light, budget and
     preference based suggestions, popular dishes first.
   - Filter results show top 20 matches and ask for a category to narrow down.

3. **Hindi / Hinglish support**
   - Examples that work locally: “Sabse accha dish kya hai?”,
     “Restaurant kab band hota hai?”, “Menu dikhao”, “मेनू दिखाओ”,
     “सबसे अच्छा खाना क्या है?”
   - Replies use Hindi/Hinglish style for common local answers.

4. **Free API layer**
   - **Groq is primary** with default model `openai/gpt-oss-20b`.
   - **Gemini is backup** with default model `gemini-2.5-flash`, used only if
     a Gemini key is also configured and Groq fails.
   - The API is called **only** when local data cannot answer. Menu, timing,
     parking, filters, and recommendations do not use free quota.
   - Strict prompt: answer only from that restaurant's admin data, never
     invent dishes/prices/timings, reply in the customer's language style.
   - If no key is configured, the API fails, or the free limit is finished,
     the customer gets a safe local fallback, not an error or invented answer.
   - Answer cache per restaurant data version saves repeat API calls.
   - Sidebar shows Smart AI status/provider, never the key.

5. **App improvements**
   - New suggestion buttons in English/Hinglish.
   - Clear chat button.
   - Menu page search + category filter for the 141-item menu.
   - Admin menu table now has Half price and Full price columns.

## What I used

- Python, Streamlit, Pandas, JSON (same as Update 1)
- Python standard library HTTP (`urllib`) for Groq/Gemini, so no new package
  is needed in `requirements.txt`
- Groq OpenAI-compatible chat completions endpoint
- Gemini `generateContent` endpoint with `x-goog-api-key` header
- API keys only from environment variables / Streamlit Secrets

## How it works

```text
Customer question
  -> Local smart chat checks restaurant data first
       -> menu / filter / recommendation / timing / FAQ answer (free)
  -> If local cannot answer and a key is configured
       -> Groq free API with strict restaurant-data prompt
       -> Gemini backup only if Groq fails and Gemini key exists
  -> If no key / API limit / error
       -> Safe fallback: information not available, ask menu/timing/etc.
```

## Files changed/added in Update 2

- `restaurant_ai/demo_menu.py` — new, 141-item Punjabi Tadka demo menu
- `restaurant_ai/llm.py` — new, Groq primary / Gemini backup layer
- `restaurant_ai/chat_engine.py` — smart filters, recommendations,
  Hindi/Hinglish, local-first + LLM fallback
- `restaurant_ai/storage.py` — demo uses full menu, full address, Maps link
- `data/restaurants.json` — regenerated with full demo menu
- `main.py` — API config/status, answer cache, suggestions, clear chat,
  menu search/category, Half/Full admin columns
- `.env.example` — new, API variable names only, no real keys
- `tests/test_update2.py` — new Update 2 tests
- `tests/test_restaurant_ai.py` — updated for real menu prices
- `README.md` — Update 2 and free API setup instructions
- `REPORT_UPDATE_2.md` — this report

## Tests I ran

- **22 automated tests passed** in total.
- New tests cover: 141-item menu, Half/Full price, Chur Chur Naan and
  Amritsari Kulcha prices, full-menu category summary, Hindi/Hinglish,
  kulcha category, price filter, family recommendation, spicy filter,
  grounded LLM prompt, Groq called only for unknown questions, Gemini backup
  when Groq fails, and safe fallback with no key.
- Streamlit AppTest passed: 3 tabs, new suggestion buttons, Smart AI status
  shown as “Not configured (local answers only)” because no key is set here,
  and no exception.
- I did **not** test with a real Groq/Gemini key because Dhruv has not created
  or shared one, and keys must never be shared in chat. The API code is tested
  with fake provider responses.

Sample answers checked:

- “Show me the menu” → 141 items, 20 categories, popular dishes
- “Paneer Butter Masala price kya hai?” → Half ₹149 / Full ₹279
- “Kulcha menu dikhao” → kulcha list with Punjabi Special Amritsari Kulcha ₹140
- “Family dinner ke liye recommend karo” → Chur Chur Naan combo, Special
  Thali, Deluxe Thali, Paneer Butter Masala, Chur Chur Naan
- “Veg dishes under 200” → top matching dishes, popular first, with count of
  more matches

## How Dhruv can check / add the free key

Run locally:

```bash
pip install -r requirements.txt
streamlit run main.py
```

Without a key, check menu, kulcha, recommendation, Hindi/Hinglish, and
Admin Panel Half/Full prices.

To enable smart open-ended answers:

1. Create a free Groq key at https://console.groq.com/keys
2. Add it to local `.env` or Streamlit Secrets as `GROQ_API_KEY`.
3. Do not paste the key in chat and do not commit it to GitHub.

Optional Gemini backup key can be added as `GEMINI_API_KEY`.

## Limits / things to know

1. **Real API key still needed** for open-ended smart answers. Local smart
   chat already works without it.
2. Free API limits can change. Local-first design and caching reduce usage,
   but a busy public app can still hit free limits; then fallback answers work.
3. Spice levels for demo dishes are sensible defaults from dish names/category
   and can be corrected by admin. Prices/categories are from the menu photos.
4. Phone/WhatsApp in demo data still needs Dhruv's real number confirmation;
   menu photos and Maps did not show a phone number.
5. JSON storage and admin login persistence on free Streamlit Cloud still
   need a database before real restaurants use the product.
6. Order cart/table booking form is Update 3. Website embed is Update 4.

## Next step

Please check this report. Tell me:

- **OK** — then I will update GitHub with Update 2; or
- what to change first.

Deployment should happen only after GitHub update and Dhruv's approval, with
the Groq key added in Streamlit Secrets by Dhruv.
