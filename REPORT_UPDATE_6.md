# Restaurant AI — Update 6 Report

Status: Built and tested locally on 20 December 2026. Approved by Dhruv on 20 December 2026 to update GitHub and deploy live on Railway.

## Why this update was needed

Dhruv added `GROQ_API_KEY` in Railway Variables himself and deployed it. Verification showed:

- `GROQ_API_KEY` exists in Railway; its value stayed masked.
- Railway service `restaurant-ai-api` is Online and the latest deployment succeeded.
- `https://web-production-01ac40dc.up.railway.app/health` returns `status: ok`.
- Local chat answers work, for example popular dishes.
- A true open-ended question returned the safe fallback instead of a Groq answer.
- Railway logs had no Groq error because the app silently swallowed LLM errors.

The likely cause found in code: the Groq system prompt sent the full restaurant JSON, including all 141 dishes. For Punjabi Tadka that was about 44,017 characters, roughly 11,000 tokens, which can exceed Groq free-tier tokens-per-minute limits.

## What I did

- Changed the LLM prompt from full-menu JSON to a compact, question-relevant context.
- The new prompt includes:
  - Restaurant profile
  - Menu category counts and total available items
  - Popular dishes
  - Up to 36 dishes most relevant to the customer's question
  - FAQs
  - Strict rules to answer only from restaurant data and not invent dishes, prices, timings, address, offers, or facilities
- Added a hard prompt cap of 9,000 characters.
- For the test grandfather/comforting-food question, the prompt is now 4,533 characters, roughly 1,133 tokens.
- Fixed conversational chat problems reported by Dhruv after using the live widget:
  - Greetings such as `hii`, `hello`, `namaste`, and `नमस्ते` are answered warmly.
  - `can u do customize in my order` now asks what customization and which dish, instead of sending menu/delivery information.
  - Specific requests such as `order me kam mirch kar do`, no onion/garlic, Jain, extra cheese/butter, less oil/salt are acknowledged and the customer is asked to put the preference in the order note for restaurant confirmation.
  - The LLM prompt also instructs natural greeting/customization conversation without guaranteeing unavailable changes.
  - Fixed widget white-on-white text risk by setting explicit dark text colours for suggestion chips, menu dish cards/prices, inputs, selects, labels, and status boxes.
- Added safe provider error logging:
  - Logs provider name and HTTP status/message for diagnosis.
  - Redacts API key values if they ever appear in an error message.
  - Customer still sees the safe fallback, not a technical error.

## What I used

- Python standard library only: `logging`, `re`, `collections.Counter`, existing `urllib` HTTP calls.
- Existing Groq primary / Gemini backup design.
- Existing local-first chat engine, so menu/timing/parking/filter answers still do not consume Groq quota.

## Files changed

- `restaurant_ai/llm.py`
- `restaurant_ai/chat_engine.py`
- `widget/restaurant-ai-widget.js`
- `tests/test_update6.py`
- `REPORT_UPDATE_6.md`

## Tests

- Full automated test suite: **42 tests passed**.
- New Update 6 tests verify:
  - Full 141-dish demo prompt stays within 9,000 characters.
  - Prompt still contains Punjabi Tadka profile, 141-item count, popular dishes, and grounding rules.
  - Kulcha question prioritises Amritsari Kulcha in context.
  - Groq payload uses the compact prompt.
  - HTTP 429 logging records status but redacts the key.
  - `hii`, `hello`, `namaste`, and `नमस्ते` greetings are answered.
  - General customization asks what change and which dish.
  - Specific Hinglish customization (`kam mirch`, `jyada mirchi`) is noted with order-note guidance.
  - Widget suggestion chips, dish cards, prices, inputs, labels, and status text have explicit dark text on white/light backgrounds, so host-website white text cannot make them white-on-white.

## Limits / still to verify after deployment

- Dhruv approved GitHub and Railway deployment on 20 December 2026.
- After deployment, the same open-ended question must be tested live to confirm Groq answers.
- If Groq still rejects the request, Railway logs should now show the HTTP status/message without exposing the key.
- The earlier Groq key pasted into Railway's AI chat must remain revoked/deleted; only the fresh key should be in Railway Variables.
- Demo phone number in profile is still unverified and should be replaced with the real phone/WhatsApp before public launch.

## Next step after Dhruv's OK

1. Push Update 6 to GitHub repo `dhruvmathur78-dev/Punjabi-Tadka-AI`, branch `main`.
2. Railway redeploys from GitHub.
3. Verify health, popular-dish local answer, and true open-ended Groq answer on the live widget/API.
4. Report live result to Dhruv.
