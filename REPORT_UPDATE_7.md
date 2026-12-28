# Restaurant AI — Update 7: Self-Service Onboarding

**Status: LOCAL ONLY.** Built and tested on this computer. Nothing pushed to
GitHub, nothing deployed, no real keys/accounts used. The live site
(https://dhruvmathur78-dev.github.io/punjabi-tadka-website/ + Railway API)
still runs the previous version. Push/deploy only after Dhruv's OK.

Preview (labelled sample data): `restaurant-ai-update7-preview.html`

## Dhruv ne jo manga, wahi banaya

Naya restaurant khud signup kare, apni timing/details/menu/FAQ/domain daale,
apni khud ki API key daale; hum sirf AI provide karein; main admin panel sirf
Dhruv ke paas, restaurant ko sirf apna limited panel.

## Kya banaya (what)

- **Signup/login** at `/owner` (also `/signup`, `/admin`): email + 12+
  character password (PBKDF2 hash), 5 galat try = 15 min lockout, session
  token hashed + 7-day expiry. Public signup se sirf restaurant owner banta
  hai — super admin kabhi nahi.
- **Owner panel** (FastAPI-served, Hindi/English labels): details/timing/
  address/phone/parking/delivery/booking, menu CRUD (Half/Full, veg, spice,
  popular, available), FAQ CRUD, website domain(s), widget colour, embed
  code copy, apne orders/bookings.
- **Apni API key:** Groq/Gemini choose karke key daalo — encrypted save,
  sirf masked status (`••••1234`) dikhta hai, Test button, delete/replace.
  Chat me restaurant ki apni key pehle; env key sirf Punjabi Tadka demo ke
  liye; key na ho/galat ho/quota khatm ho to local menu answers chalte hain.
  Koi restaurant Dhruv ki key kabhi use nahi karega.
- **Domain auto-allow:** owner apna domain daalta hai, sirf wahi website us
  restaurant ka widget API use kar sakti hai (dusra domain 400 blocked).
  Punjabi Tadka ka live origin pehle jaisa allowed hai.
- **Main admin (sirf Dhruv):** saare restaurants, owner email, chats/orders
  usage, key provider (plain key kabhi nahi), kisi ko ON/OFF karna.
  OFF restaurant ka public API 403 deta hai.
- **Database:** SQLite locally (stdlib), JSON demo auto-migrate hota hai
  (Punjabi Tadka 141 dishes DB se bhi chalta hai). Postgres/Supabase schema
  `docs/supabase_schema.sql` me ready hai.

## Kya use kiya (using what) / kaise (how)

- Python stdlib `sqlite3`, existing PBKDF2 auth + lockout reuse.
- Key encryption: `cryptography` Fernet (pinned `cryptography==44.0.3`)
  jab `ENCRYPTION_KEY` set ho; warna stdlib HMAC authenticated-encryption
  fallback with a clearly-labelled DEV-ONLY secret + warning log.
- Dynamic CORS middleware: env origins + per-restaurant registered domains
  + same-origin; `*` kabhi nahi. Rate limits signup (5/min), login (10/min),
  key save/test (10/5 per min). CSP headers owner pages par bhi.
- Tenant isolation logic `owner_service.py` me hai: har function sirf
  logged-in owner ke apne restaurant ko chhoota hai; super-admin check bhi
  wahi hota hai.

## Files changed

New: `restaurant_ai/db.py`, `restaurant_ai/keyvault.py`,
`restaurant_ai/owner_service.py`, `examples/owner-panel.html`,
`docs/supabase_schema.sql`, `tests/test_update7.py`, this report.
Changed: `api.py` (auth/owner/admin routes, dynamic CORS, /owner page),
`restaurant_ai/api_service.py` (DB restaurants, own-key chat, disabled
check, usage), `restaurant_ai/api_security.py` (owner-page CSP),
`requirements-api.txt` (+cryptography), `.env.example`, `.gitignore`
(db files), `README.md`, `DEPLOYMENT.md`.

## Tests

- **101 tests passed** (92 purane + 9 naye Update 7): signup/login/session,
  password policy, lockout, tenant isolation (A ka data B nahi dekh/delete
  kar sakta, owner admin endpoints 403), domain normalise/register, key
  encrypted-at-rest (raw DB me plain key nahi) + masked + mock test-key,
  tamper detection, own-key-first / env-only-for-demo, super-admin disable
  (public 403), demo 141 menu DB se.
- `node --check widget/restaurant-ai-widget.js` OK.
- Real FastAPI TestClient smoke (throwaway venv + temp DB): health/owner
  200, docs 404, signup→login→menu→domain→key masked, owner→admin 403,
  own domain 200, evil domain 400, preflight 200, demo 200, chat `hii`
  sahi jawab, owner CSP present.

## Limits (sachhi baatein)

- **Postgres adapter abhi nahi:** schema ready hai, lekin code abhi SQLite
  chalata hai. Railway par SQLite restart par reset ho sakta hai — real
  restaurants se pehle Supabase `DATABASE_URL` wala step karna hoga.
- Orders/bookings abhi bhi private JSON records me hain (owner panel wahi
  dikhata hai); DB migration ke saath ye bhi move honge.
- Email verification / password reset abhi nahi; signup rate-limited hai.
- `ENCRYPTION_KEY` kho gaya to saved owner keys decrypt nahi hongi
  (owner dobara key daalega). Production me ye set karna zaroori hai.
- Streamlit admin panel pehle jaisa hai; naya owner panel FastAPI par hai.

## Dhruv-last deploy steps (OK ke baad, keys last)

1. Free Supabase project (no card) → `docs/supabase_schema.sql` run →
   host par `DATABASE_URL` (adapter step ke saath).
2. Host variables me `ENCRYPTION_KEY` (Fernet key, command `.env.example`
   me), `SUPER_ADMIN_EMAIL`, `SUPER_ADMIN_PASSWORD_HASH` (sirf hash).
3. GitHub push + Railway deploy (Dhruv ke OK ke baad hi).
4. Live test: test restaurant signup, menu/domain/key, test page par embed,
   dusra domain blocked confirm, Punjabi Tadka demo ab bhi sahi.
5. CI/CodeQL workflow files GitHub permission ki wajah se push se bahar
   rahenge (zip me hain, note ke saath) — pehle jaisa manual step.

## Next

Dhruv preview + ye report check kare. OK mile to push/deploy plan; changes
chahiye to pehle local fix, phir dobara report.
