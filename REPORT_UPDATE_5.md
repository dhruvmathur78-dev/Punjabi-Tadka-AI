# Restaurant AI — Update 5 Report

Date: 19 December 2026  
Status: **Approved by Dhruv on 19 December 2026 to update GitHub and start deployment. API key still to be added in the last step.**

Update 5 was built after Dhruv said: “Start Update 5 — deployment preparation.”
Dhruv's plan is: deploy after all updates, then connect Restaurant AI to his
Punjabi Tadka website.

## Deployment plan prepared

Restaurant AI will go live in two free parts:

1. **Backend API + widget on Render**
   - FastAPI service `restaurant-ai-api`
   - Public chat/menu/order/booking API
   - Widget JavaScript and demo page
2. **Standalone app + Admin Panel on Streamlit Community Cloud**
   - `main.py`
   - Chat, Menu, Order, Book Table, Admin Panel

After both are live:

3. Add widget script to the live Punjabi Tadka website.
4. Set `ALLOWED_ORIGINS` to the website domain.
5. Add Groq API key in Render + Streamlit secrets at the end.
6. Test live chat/menu/cart/order/booking on the real website.

## What I did

1. **Render deployment file**
   - New `render.yaml` for one-click Blueprint deployment.
   - Free plan, Python runtime, build/start commands, `/health` check.
   - Environment variables declared without real secrets:
     `ALLOWED_ORIGINS`, `GROQ_API_KEY`, `GROQ_MODEL`,
     `GEMINI_API_KEY`, `GEMINI_MODEL`.
   - Secret values use `sync: false`, so Dhruv enters them only in Render.

2. **Other API hosting options**
   - New `Procfile` for Procfile-based hosts.
   - New `Dockerfile` for Docker-based hosts.
   - API `/health` endpoint added for hosting health checks.
   - API version updated to 0.5.0.

3. **Streamlit deployment polish**
   - New `.streamlit/config.toml` with green Restaurant AI theme.
   - Requirements given minimum versions for more stable deployment:
     Streamlit/Pandas and FastAPI/Uvicorn.

4. **GitHub Actions tests**
   - New `.github/workflows/tests.yml`.
   - Every push/pull request runs unit tests and widget JavaScript check.

5. **Deployment guide**
   - New `DEPLOYMENT.md` with exact step-by-step instructions for:
     - Render API deployment
     - Streamlit standalone deployment
     - Connecting widget to Punjabi Tadka website
     - Adding Groq key in the last step
     - Live testing checklist
     - Free-hosting limits and database warning

6. **README and preview**
   - README now starts with features, deployment link, and preview image.
   - New preview: `screenshots/restaurant-ai-preview.svg`.
   - Resume-ready project description added to README.

## Resume project line prepared

**Restaurant AI — Multi-Restaurant Chatbot Platform**  
Built a standalone + website-embeddable AI assistant for restaurants/cafes
using Python, Streamlit, FastAPI, and JavaScript, with separate admin logins,
141-item demo menu, Hindi/Hinglish smart chat, order cart, table booking,
Groq/Gemini free-API fallback, and a one-script-tag website widget.

This line is ready to add after live deployment links are available. I did
not edit Dhruv's resume in this update.

## Files changed/added in Update 5

- `render.yaml` — new Render Blueprint
- `Procfile` — new API start command
- `Dockerfile` — new API container option
- `.streamlit/config.toml` — new Streamlit theme/config
- `.github/workflows/tests.yml` — new CI tests
- `DEPLOYMENT.md` — new deployment guide
- `screenshots/restaurant-ai-preview.svg` — new preview image
- `api.py` — `/health` endpoint and version 0.5.0
- `.env.example` — `ALLOWED_ORIGINS` added
- `requirements.txt`, `requirements-api.txt` — minimum versions
- `README.md` — features, preview, deployment, resume line
- `REPORT_UPDATE_5.md` — this report

## Tests I ran

- **34 automated tests passed**.
- Streamlit config TOML parsed successfully.
- `render.yaml` and GitHub Actions workflow YAML parsed successfully;
  service name verified as `restaurant-ai-api`.
- Widget JavaScript syntax check passed.
- FastAPI TestClient passed:
  - `/health` 200
  - `/demo` 200
  - `/widget.js` 200
  - `/api/restaurants/punjabi-tadka` 200
- Streamlit AppTest passed with 5 tabs and no exception.
- No customer order/booking/admin file was left in the package.

## Free deployment limits to know

- Render free API can sleep after inactivity; first widget request may take
  about a minute to wake.
- Streamlit free app can sleep after inactivity; visitor may need to wake it.
- JSON files can reset on free hosting and Streamlit/Render do not share a
  disk. This deployment is good for demo, portfolio, and pilot testing.
- Before real restaurants depend on daily orders/bookings, move data to a
  shared database such as Supabase/Postgres.
- No online payment or automatic WhatsApp/SMS/email notification yet.

## What Dhruv will need during actual deployment

- Render account sign-in with GitHub
- Streamlit Community Cloud sign-in
- Punjabi Tadka website live URL
- Groq free API key, added only in deployment secrets at the end
- Strong main-admin password for first Admin Panel setup

No password or API key should be sent in chat.

## Next step

Please check this report and preview. Tell me:

- **OK** — then I will update GitHub with Update 5 and start live deployment
  preparation with you; or
- what to change first.

Actual deployment will need Dhruv's Render/Streamlit sign-in steps. After API
and website are live, we connect the widget to Punjabi Tadka website and add
the Groq key in the last step.
