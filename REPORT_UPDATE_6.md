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

## Live deployment check and small header fix

Update 6 was pushed to GitHub as commit `f6022766fd47db7052d79f76b10df0366c10a5f6` and Railway deployment was Online/successful. Live tests passed for `hii`, `hello`, `namaste`, general customization, and `chur chur nan me jyada mirchi ho sakti h kya`; health was ok and the live widget contained the dark-text fix.

A true open-ended question still returned fallback. Railway logs showed:

```text
Groq request failed: HTTP 403 error code: 1010
```

This is a provider/Cloudflare-style request block, not an invalid-key 401 response. A small local fix now sends explicit `Accept: application/json` and `User-Agent: RestaurantAI/1.0 ...` headers instead of Python urllib's default user agent. Tests still pass: **42 tests passed**. Dhruv approved pushing/deploying this header fix on 20 December 2026; open-ended live retest follows deployment.

## Video white-text follow-up

Dhruv sent a video showing chat messages and suggestion chips appearing white on the light widget background until selected. The widget CSS now uses stronger scoped `!important` dark-text/light-background rules for messages, suggestion chips, inputs, selects, textareas, and placeholders, plus `color-scheme: light`. The API also serves `/widget.js` with `Cache-Control: no-store, max-age=0` so browsers should not keep an old widget file. Tests still pass: **42 tests passed**. Dhruv approved pushing/deploying this follow-up on 20 December 2026; after deployment, a hard refresh may still be needed once on a browser that cached the old widget.

## Groq empty-answer follow-up

After the header fix, Railway logs no longer showed HTTP 403/1010. Instead they showed `Groq returned an empty answer`. The default Groq model is a gpt-oss reasoning model, so the previous 400 completion-token cap could be spent on reasoning before visible content. A small local fix raises Groq `max_completion_tokens` to 1200 and sends `reasoning_effort: low` for gpt-oss models. Tests still pass: **42 tests passed**. Dhruv approved pushing/deploying this follow-up on 20 December 2026 and retesting the open-ended question live.

## Groq live success and grounding follow-up

The empty-answer fix was pushed as commit `0f933d7b9d578f6b36fb15548c77431a52bf2dad`. Live open-ended Groq chat then worked and recommended Special Thali for the grandfather/comforting question; health remained ok. The answer also guessed thali contents that are not in the supplied menu description, so a small local prompt follow-up now explicitly forbids inventing ingredients, thali/combo contents, cooking method, nutrition, or health effects unless the supplied description lists them. Tests still pass: **42 tests passed**. Dhruv approved pushing/deploying this grounding follow-up on 20 December 2026.

## Suggestion white-text inline-style follow-up

Dhruv reported suggestion text still appeared white and answers were not correct for him. The widget now also sets inline `!important` background/text styles directly on bot messages and suggestion chips, plus inline light styling on the chat input, so host-page CSS cannot override them through normal cascade. Tests still pass: **42 tests passed**. If his browser still shows the old widget after deployment, the website script URL may also need a cache-busting version query because an already-cached old `widget.js` cannot update itself. Dhruv approved pushing/deploying this follow-up on 20 December 2026; exact wrong question/answer is still needed to fix answer quality.

## Response protection follow-up

Dhruv's video showed the chatbot giving unrelated/generic answers, including Python/API automation guidance for ordering and invented app/confirmation/delivery-time steps. Local response protection now blocks code, programming, API/authentication, automation, homework, essay, and prompt-injection style requests before the LLM, politely redirecting to menu/order/booking/timing/location/parking help. Order how-to questions now get exact widget steps: Menu tab Add, Cart tab check, fill name/phone/order type, send request, restaurant final confirmation. The LLM prompt also forbids code/API/internal details and invented confirmation/delivery steps. User chat bubbles now get inline white text on green. Tests: **43 tests passed**. This follow-up is local only until Dhruv says OK to push/deploy.
