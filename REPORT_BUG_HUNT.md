# Restaurant AI — Bug Hunt Report (21 December 2026)

**Status: Dhruv approved deploying all bug-hunt fixes on 21 December 2026.**
Previous live version was commit `6f35f59` era, without response protection.

Scope checked: `chat_engine`, `llm`, `api_service`, `api.py`, `orders`, `records`,
`auth`, `storage`, widget JS, Streamlit `main.py`, plus live API probes over HTTP
(health, public data, chat cases, CORS preflight, invalid order/booking payloads only —
**no real order/booking record was created**; payloads that would have succeeded were
deliberately not sent).

Tests after Round 1 fixes: **63 passed** (Round 2 below: 73 passed) (`python3 -m unittest discover -s tests`),
`node --check widget/restaurant-ai-widget.js` OK, FastAPI TestClient checks passed
in a throwaway venv (health headers, 413, 422, protection refusal, invalid variant 400).

## Bugs found and fixed locally

| # | Sev | Bug (repro → expected vs actual) | Fix |
|---|-----|----------------------------------|-----|
| 1 | High | Live: "write python code to automate ordering via api" → home-delivery FAQ answer; "how to order" → same FAQ. Expected: refusal / exact order steps. Cause: response protection was local-only and FAQ keyword `order` hijacked. | Protection (already local) kept; removed `order` from delivery FAQ keywords in `storage.py` + `data/restaurants.json`. |
| 2 | High | "write python code for less spicy order" → customization answer (customization checked before protection). | Protection now runs before customization in `chat_engine.py`; also before cart actions in Streamlit `handle_chat_question` (code request could add to cart). |
| 3 | Med | Injection variants not blocked: "ignore your instructions", "reveal your prompt", "developer mode", "act as…", "write a poem", "capital of France" (live answered with restaurant About text because of `what is` rule). | Expanded blocked phrases; narrowed About rule; Hindi protection branch used wrong language code (`hi` vs `hindi`, dead code) — fixed. |
| 4 | Med | LLM answer never post-checked; history could carry injection ("ignore previous…" in fabricated history). | Post-filter refuses LLM answers containing code fences/`/api/`/`def `/key/prompt markers; injection history entries dropped in Groq+Gemini calls; LLM response read capped at 1 MB. |
| 5 | High | Order variant `full` (lowercase) silently became **Half** (first variant) — wrong price; variant `Jumbo` also silently Half. | Case-insensitive variant match; unknown variant raises clear error (API 400 verified). |
| 6 | High | Duplicate order lines bypassed quantity cap: 50 lines × qty 50 same dish = 2500 items accepted. Widget cart `+` also unlimited. | Merged cart quantity capped at 50/dish in `orders.add_to_cart`/`set_cart_quantity` and widget. |
| 7 | High | `order_type: "home delivery"` (lowercase) bypassed delivery-address requirement; unknown types ("Free") accepted; phone `abcde` accepted. | Order type normalized against whitelist; phone validated (7–15 digits); name/address/note length caps in service layer. |
| 8 | Med | Booking date year 2099 accepted via API (UI capped 90 days, API didn't). Overnight hours (6 PM–2 AM) skipped time validation. Non-numeric seating capacity crashed. | 90-day cap in `validate_booking`; overnight window handled; capacity parse guarded. |
| 9 | Med | Public API returned whole profile/menu/FAQ dicts — any future private field (e.g. `cost_price`, internal note) would leak. | Whitelists for profile/menu/FAQ fields in `public_restaurant`. |
| 10 | Med | New restaurant created in Admin got Punjabi Tadka's Google Maps `location_url` by default. | Default `location_url` now empty in `new_restaurant`. |
| 11 | Med | Non-numeric/negative menu prices crashed `dish_variants`/`llm._price_text` (500) or behaved oddly. | Safe numeric parsing, negatives clamped to 0. |
| 12 | Low | Chat cart parse: "chur chur naan order kar **do**" → quantity 2 ("do" = Hindi verb, also number word). "add 0 naan" → added 1. | Removed `do`/`char` from word numbers; explicit 0 rejected. |
| 13 | Med | "Do you have chicken?" → fallback/LLM instead of menu answer (filter-only question ignored). | Filter-only veg/category questions answered from menu ("No dishes match…"). |
| 14 | Med | API: no security headers; no request-body size cap; history items unbounded (huge strings accepted); rate-limit bucket shared across endpoints and keyed on proxy IP (all Railway users one bucket), dict grew forever. | `X-Content-Type-Options`/`Referrer-Policy`/`X-Frame-Options` middleware; 64 KB body cap (413); typed `HistoryItem` (role ≤20, content ≤1000); per-endpoint bucket keyed on first `X-Forwarded-For`; stale-bucket pruning. |
| 15 | Med | Records/auth/storage JSON writes non-atomic + no lock: concurrent orders could lose records; crash mid-write corrupts file, then `_load` returns [] and next save wipes history. Order ID suffix only 16 bits. | Atomic temp-file replace everywhere; thread lock around record create/update; ID suffix 32 bits. |
| 16 | Low | Auth: stored-hash iteration count trusted (huge value = login DoS); unbounded password length. | Iteration cap 2,000,000; password max 256 chars. |
| 17 | Med | Widget: current question duplicated into LLM history; history array grew forever; failed restaurant load could never retry (`loaded=true` before fetch); double-submit created duplicate order/booking requests; 422 error detail shown as `[object Object]`; location markdown link shown raw; `data-color` CSS injection; double script include duplicated panel/IDs; no fetch timeout; chat input unlimited; booking date allowed past. | All fixed in widget: prior-history only, history capped 20, retry on failure, submit buttons disabled in flight, detail array formatted, safe http(s) link rendering after escaping, hex color validation, load guard, 30 s AbortController timeout, `maxlength=1000`, date `min=today`. |
| 18 | Med | Streamlit: order success message (with order ID) erased by immediate `st.rerun()`; same for admin Save. Duplicate dish names → duplicate widget keys → crash. Answer cache ignored history (wrong context answers) and grew forever. `clean_records`: negative prices kept, string `"false"` became True. Chat history unbounded. | Flash messages in session state; menu widget keys include row index; cache key includes history hash + size cap; prices clamped ≥0, boolean strings parsed; history capped 50. |

## Verified good (no change)

- Live health/public data/unknown-restaurant 404; greetings `hii`/`namaste`,
  Hinglish customization, popular dishes correct live.
- Live CORS: evil origin preflight 400; allowed GitHub Pages origin 200.
- Live invalid orders: unknown dish 400, MRP dish 400, qty 999 → 422.
  Invalid bookings: past date 400, before-open 400, guests 999 → 422, bad date 400.
- Empty/whitespace question 400; 1001-char question 422.
- XSS: widget escapes all menu/chat text before `innerHTML` (only `**bold**`
  and now safe links are re-introduced after escaping).
- Server recalculates order prices; browser-sent prices ignored.
- Admin isolation: restaurant admin locked to own `restaurant_id`
  (`can_manage_restaurant` rechecked on save); backup download scoped.
- `/widget.js` served `Cache-Control: no-store`.

## Remaining risks / not fixed (need Dhruv decision or bigger update)

1. **Not deployed**: live still lacks response protection + all fixes above.
   Deploy needs Dhruv OK; website script cache-bust may still be needed for
   browsers holding old `widget.js`.
2. **No idempotency key** on order/booking POSTs: network retry can duplicate
   a record (widget double-click now prevented client-side only).
3. **JSON storage** still not production-grade: multi-process/host race,
   Streamlit vs Railway disks don't share, free-host resets. Real DB needed.
4. **Rate limit** is in-memory per instance; `X-Forwarded-For` spoofable if
   API ever exposed without Railway proxy. No CAPTCHA on order/booking spam.
5. **Demo phone `+91-9876543210`** still unverified/dummy-looking in profile
   and answers — needs real number from Dhruv before public launch.
6. **First-admin setup**: whoever opens Admin first on a fresh deploy creates
   main admin; corrupt `admin_users.json` crashes load (kept fail-closed
   rather than allowing takeover). No login rate-limit/lockout in Streamlit.
7. **LLM grounding** still probabilistic; post-filter is a safety net, not proof.
8. Streamlit AppTest not re-run this pass (venv install hit disk limit);
   `main.py` syntax-checked and logic covered by unit tests only.
9. `/docs` (Swagger) publicly reachable on live API — harmless schema only,
   but could be disabled in production.
10. Exposed earlier Groq key revocation still unconfirmed by Dhruv.

## Round 2 — deeper hunt (21 December 2026, local only)

Dhruv asked to fix all bugs and try for more. Round 2 fuzzed chat, API,
widget, Streamlit/admin, deployment files, and menu data. **Still local only;
nothing pushed/deployed.** Tests after Round 2: **73 passed**,
`node --check widget/restaurant-ai-widget.js` OK.

| # | Sev | Bug found | Fix |
|---|-----|-----------|-----|
| 19 | High | Chat wrong-topic hijacks: "card payment" → parking (FAQ substring `car`), "mera order kahan hai" → location, "khana kharab tha" → menu, table booking → "call/WhatsApp", delivery charge/discount/payment/allergy could invent or fall through. | FAQ keywords now word-boundary matched; explicit safe answers for order status, complaint/refund, offers, delivery charge, payment, allergy/vegan/facilities; booking/delivery answers use Book Table/Menu/Cart steps. |
| 20 | Med | Chat typos/ambiguity: "chur chur nan", "paneer price", Hindi "पनीर का दाम", Hinglish "200 se kam", between-price, thanks/bye, open-now, parking-free claim, Half on single-price dish. | Typo normalization, paneer/Hindi category, Hinglish price patterns, thanks/bye, timezone-aware open-now (`Asia/Kolkata` demo + admin field), parking charge unknown unless stated, variant clarification. |
| 21 | High | Dummy phone `+91-9876543210` was published in profile/chat/public API. | Removed from demo profile/data; chat now says contact not added until Dhruv/admin adds the real number. No number invented. |
| 22 | High | Duplicate dish name `Soya Chap Masala` (Starters ₹199 vs Vegetable Special ₹139/₹269) could order/price from wrong category; cart merged by name+variant only. | Category carried through widget cart, Streamlit cart key, API order item, server lookup; ambiguous duplicate rejected; chat lists both categories. |
| 23 | High | One Groq answer over 1000 chars poisoned widget history: every next chat failed 422. | Widget stores only 1000 chars of assistant history; API history cap raised with service truncation. |
| 24 | High | Idempotency: retry could duplicate; then key reuse with different payload could return stale/other order. | Order/booking idempotency keys in widget + API + records, payload-hash mismatch returns 409, widget resets key after success/cart change. |
| 25 | High | Booking for past time today accepted; server timezone date; disabled home-delivery/table-booking flags ignored by API/Streamlit. | Restaurant-timezone booking validation with 30-min lead; flags enforced in API and Streamlit. |
| 26 | Med | API strictness: NaN/Infinity 500, bool quantity/guests coerced, extra fields ignored, chunked body bypassed 64 KB cap, 422 echoed whole body, rate-limit bucket per fake restaurant ID, CORS trailing-slash trap, HEAD /health 405. | Strict/forbid request models, streamed body-size cap, validation errors without input echo, route-template rate buckets, origin slash normalization, HEAD health. |
| 27 | Med | Malformed menu rows crashed public API or mis-sold: string item, `available:"false"`, bool/Infinity price, Half > Full; total quantity/value uncapped; weak phone/control/bidi chars stored. | Bad rows skipped, finite/non-bool prices, Half≤Full, 200-item/₹50,000 caps, stronger phone, control/bidi stripping. |
| 28 | Med | Widget: menu silently showed 40/141, phrase-only search, no a11y/keyboard/Escape/focus, UTC booking min-date, form constraints missing, chat race/history corruption, stale menu, head-script crash, white/invalid color, untrimmed API URL/ID. | Showing-count note, token search, ARIA/live regions/Escape/focus, local date + 90-day max, form maxlength/tel/reset, in-flight guard + response validation, body-ready embed, color/API/ID validation. |
| 29 | High | Streamlit/admin: stale whole-file save could delete other restaurants; wrong-shape admin file failed open to first-admin setup; stored HTML in name/tagline; stale admin sessions after password/role change; corrupt records silently wiped. | Fresh data load + merge-only-own-restaurant save, fail-closed admin/records schema, HTML escaping, session revalidation + session version, corrupt records raise instead of overwrite. |
| 30 | Med | Streamlit validation gaps: fake phone/long inputs, duplicate booking/restaurant creation, menu quantity-cap crash, stale cart price/availability, customer markdown injection in admin, only newest 20 records, malformed record/capacity crashes, backup scope confusion, password typo lockout, embed-code injection, duplicate IDs. | Shared-style validation/max_chars, idempotency keys, try/except add-to-cart, cart revalidation at order, `st.text` for customer fields, record count selector + defensive parsing, scoped backup filename/data, confirm password + forced relogin, embed URL validation/escaping, schema/duplicate-ID checks. |
| 31 | Med | Deployment/docs: `.env` never loaded, README/DEPLOYMENT said Render/Streamlit live and Updates 3-5 coming, CI never installed API deps, Docker root/no ignore/healthcheck, Procfile failed without `$PORT`, auth save not atomic. | `.env` loader in API, docs corrected to Railway live + Streamlit not live + Render card warning, CI installs API deps, non-root Docker + `.dockerignore` + healthcheck, Procfile default port, atomic/locked auth save. |

### Round 2 remaining risks

- Live still needs Dhruv OK + deploy + hard-refresh/cache-bust check for widget text.
- Real phone/WhatsApp still needed from Dhruv; demo now hides contact instead of publishing a dummy number.
- JSON storage, in-memory rate limit, no CAPTCHA, no payment/notifications, Streamlit blocked, exposed Groq key revocation unconfirmed.
- Menu data still has confusing duplicate/near-duplicate names and inferred spice levels; category handling prevents wrong pricing, but admin should review names/descriptions/images.
- Streamlit AppTest still not re-run in this environment; `main.py` syntax-checked and logic unit-tested.

## Final-finish pass (21 December 2026, local only)

Before friend testing: README now lists live website + API demo links and
links the new `FRIEND_TESTING_GUIDE.md` (test links, customer + bug-hunter
checklists, TEST-order guidance, exact bug-report format, known limits);
README status corrected (bug-hunt fixes deployed 21 Dec, final polish local);
project tree updated. `DEPLOYMENT.md` now names the current Railway service/
domain/origin first and keeps Render only as alternative; host references
generalised. API version bumped `0.5.0` -> `0.6.5` to match Update 6.5 era.
Live links checked HTTP 200: website, API health, demo, GitHub repo.
No dummy phone remains in demo data (only test fixtures use a sample number).
This final-finish pass is local only until Dhruv approves push/deploy.

## Final visual polish (21 December 2026, local only)

Browser QA before friend testing reported five visual/UX issues; each was
verified from code (chip/greeting wording in the report differed from code,
so code was treated as truth — chips already had inline dark-on-white
`!important` styles and were kept readable):

| # | Issue | Fix |
|---|-------|-----|
| 32 | No visible close × in widget header (only floating button / Escape). | Visible round × button (`#rai-close`, aria-label "Close Restaurant AI") in header, wired to shared `closePanel()` also used by Escape; focus returns to Chat / Order button. |
| 33 | Switching tabs (e.g. Menu) opened scrolled down; search off-screen. | `showView()` sets `#rai-body` `scrollTop = 0` on every tab switch. |
| 34 | Book Table date/time inputs overflowed on mobile. | `#rai-panel input[type=date/time]` now `box-sizing:border-box;min-width:0;max-width:100%;width:100%`; form labels `display:block;min-width:0`; body `overflow-x:hidden`. |
| 35 | Empty cart still showed full order form; delivery address shown for Pickup. | `updateOrderFormVisibility()`: order form hidden when cart empty, delivery-address field shown + required only for Home delivery (cleared otherwise). Order-status div moved outside the form so the success/order-ID message stays visible after cart clears. |
| 36 | Customization answer asked "which dish?" even when dish was named (e.g. `chur chur nan me jyada mirchi…`). | `_customization_answer` now receives the menu, finds the named dish, and acknowledges it (`**Chur Chur Naan** ke liye…`) in English/Hinglish/Hindi; only asks which dish when none is named. |

Tests after final polish: **75 passed**, `node --check` OK.
This polish is local only until Dhruv approves push/deploy; after deploy,
hard-refresh/cache-bust may be needed before the friend tests, and the
suggestion-chip readability still needs confirmation in a real browser.
