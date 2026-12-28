# Restaurant AI — Deployment Guide

Restaurant AI has two live parts:

1. **Backend API + website widget** — currently live on Railway Trial/Free at
   https://web-production-01ac40dc.up.railway.app. Render is an alternative,
   but it asked this account for card verification despite the Free plan.
2. **Standalone app + Admin Panel** — Streamlit Community Cloud deployment is
   not live yet (sign-in was blocked); steps below are for when access works.

The Punjabi Tadka website stays separate. After the API is live, add the
widget script to that website.

> Free hosting can sleep when idle, so the first request may be slow.
> Local JSON files can reset on free hosting. Use this deployment for demo /
> portfolio / pilot testing. Add a real database before real restaurants
> depend on daily orders and bookings.

## Step 1 — Push latest code to GitHub

Repository: `dhruvmathur78-dev/Punjabi-Tadka-AI`, branch `main`.

Never commit:

- `.env`
- `.streamlit/secrets.toml`
- `data/admin_users.json`
- `data/orders.json`
- `data/bookings.json`
- Any Groq/Gemini API key

## Step 2 — Deploy API (Railway used; Render alternative)

Current live service: Railway project `desirable-forgiveness`, service
`restaurant-ai-api`, public domain `web-production-01ac40dc.up.railway.app`,
health check `/health`, `ALLOWED_ORIGINS=https://dhruvmathur78-dev.github.io`.
Railway auto-deploys from GitHub `main`. The Render steps below are only an
alternative if Railway trial/credit ends.

1. Open Render dashboard and sign in with GitHub.
2. Choose **New → Blueprint** and select `Punjabi-Tadka-AI`.
   Render reads `render.yaml` automatically.
   - Service name: `restaurant-ai-api`
   - Plan: Free
   - Build: `pip install -r requirements-api.txt`
   - Start: `uvicorn api:app --host 0.0.0.0 --port $PORT`
   - Health check: `/health`
3. When Render asks for environment variables:
   - `ALLOWED_ORIGINS` — exact website origin(s), comma-separated, e.g.
     `https://dhruvmathur78-dev.github.io`. Never `*` (it is ignored).
     Add each new restaurant website origin here before embedding.
   - `ENVIRONMENT` — `production` (enables HSTS behind the TLS proxy).
   - Do NOT set `ENABLE_API_DOCS` on the live host — /docs stays off.
   - `GROQ_API_KEY` — leave blank first; add it in the last step.
   - `GEMINI_API_KEY` — optional backup; leave blank if not using.
4. Deploy and wait for the live URL, for example:
   `https://restaurant-ai-api.onrender.com`
5. Test these URLs:
   - `/health`
   - `/docs` — should return 404 on the live host (docs are local-only)
   - `/demo`
   - `/api/restaurants/punjabi-tadka`
   - `/widget.js`

Manual alternative: **New → Web Service**, runtime Python, free plan,
build/start commands above.

## Step 3 — Deploy standalone app on Streamlit Community Cloud

1. Open Streamlit Community Cloud and sign in.
2. Connect GitHub and choose **Create app**.
3. Select:
   - Repository: `dhruvmathur78-dev/Punjabi-Tadka-AI`
   - Branch: `main`
   - Main file path: `main.py`
   - App URL: choose a short name if available, for example
     `restaurant-ai-dhruv`
4. Open **Advanced settings**:
   - Python version: 3.12
   - Secrets: leave blank first; add Groq key in the last step.
5. Deploy and test Chat, Menu, Order, Book Table, and Admin Panel.
6. First Admin Panel visit creates the main admin. Use a password of at
   least 12 characters and do not share it in chat. Then turn on MFA in
   Admin Panel → Login security (MFA) and save the recovery codes.

## Step 4 — Connect widget to Punjabi Tadka website

After the website is live and the API URL is known, add this before
`</body>` in the website HTML, then push the website update to GitHub:

```html
<script
  src="https://YOUR-API-DOMAIN/widget.js"
  data-restaurant-id="punjabi-tadka"
  data-api-url="https://YOUR-API-DOMAIN"
  data-color="#1B5E20">
</script>
```

Then set the API host `ALLOWED_ORIGINS` to the website origin, for example:

```text
https://dhruvmathur78-dev.github.io
```

Use the exact live website origin. If the website uses a custom domain,
use that domain instead.

## Step 5 — Add Groq API key in the last

1. Create a free Groq key from the Groq console.
2. Add it only in deployment secrets:
   - Railway → `restaurant-ai-api` → Variables → `GROQ_API_KEY` (or Render Environment if using Render)
   - Streamlit Cloud → App settings → Secrets:

     ```toml
     GROQ_API_KEY = "your-key"
     GROQ_MODEL = "openai/gpt-oss-20b"
     ```

3. Optional Gemini backup:

     ```toml
     GEMINI_API_KEY = "your-key"
     GEMINI_MODEL = "gemini-2.5-flash"
     ```

4. Never paste the key in chat, GitHub, website HTML, or widget code.
5. Redeploy/restart both services and test an open-ended question.

Local menu/filter/recommendation answers work without the key. The key is
only for open-ended questions local data cannot answer.

## Step 6 — Live testing checklist

- [ ] API `/health` returns ok
- [ ] Widget demo `/demo` opens and chat answers
- [ ] Punjabi Tadka website shows Chat / Order button
- [ ] “Sabse accha dish kya hai?” returns popular dishes
- [ ] Menu search finds kulcha/paneer/thali
- [ ] Add Paneer Butter Masala Full to cart; total is correct
- [ ] Test order request gives order ID
- [ ] Test table booking gives booking ID
- [ ] Standalone Streamlit app opens on mobile
- [ ] Admin login works; separate restaurant admin sees only own restaurant
- [ ] Admin can see/update order and booking status
- [ ] No API key visible in GitHub, website source, or browser widget code

## Known free-deployment limits

- Free API hosting can sleep after inactivity; first widget request may take
  about a minute to wake.
- Streamlit free app can sleep after inactivity; visitor may need to wake it.
- JSON data/admin/order/booking files are not a production database.
- Streamlit and the API host do not share the same local disk, so admin edits made
  in Streamlit may not automatically appear in the API until data is moved
  to a shared database or redeployed from GitHub.
- No online payment or automatic WhatsApp/SMS/email notification yet.

## Recommended next production upgrade

Move restaurants, admin users, orders, and bookings to a shared database
such as Supabase/Postgres, then make Streamlit Admin Panel and FastAPI read
and write the same database. After that, add notifications and payment.


## Update 7 self-service — deploy steps (Dhruv-last, keys last)

Status: built and tested locally only; the live site still runs the previous
version until Dhruv approves push/deploy.

1. **Database (free, no card):** create a free Supabase project, run
   `docs/supabase_schema.sql` in its SQL Editor, and set `DATABASE_URL` on
   the API host. Until this adapter step is done the app uses local SQLite
   (`data/restaurant_ai.db`), which can reset on host restart — fine for
   demo, not for real tenants.
2. **ENCRYPTION_KEY:** generate a Fernet key and set it in host variables
   only (command in `.env.example`). Without it a labelled dev-only secret
   is used; never run real restaurants that way. Losing this key means
   saved owner API keys cannot be decrypted (owners re-paste their key).
3. **Main admin (Dhruv only):** set `SUPER_ADMIN_EMAIL` and
   `SUPER_ADMIN_PASSWORD_HASH` (hash only, never a plain password) in host
   variables. Public signup can only create restaurant owners.
4. Push/deploy after Dhruv's OK, then test: `/owner` signup with a test
   restaurant, add menu + domain + own key, embed on a test page, confirm
   another domain is blocked and Punjabi Tadka demo still answers.
5. Owner API keys are entered by each owner in `/owner` only — never in
   chat, GitHub, or the embed code.
