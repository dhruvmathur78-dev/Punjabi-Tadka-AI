# Security — Restaurant AI

Status: security update built **locally** (27 Dec 2026). Nothing here is live
until Dhruv approves the report and it is pushed/deployed.

## What protects what

| Area | Protection |
|---|---|
| Transport | Host-managed HTTPS (Railway/GitHub Pages/Streamlit). API sends HSTS on HTTPS / `ENVIRONMENT=production`. |
| CORS | Never `*` by default. Default allow-list: `https://dhruvmathur78-dev.github.io` + localhost dev origins. `ALLOWED_ORIGINS` (comma-separated exact origins) overrides; a `*` entry is ignored with a warning. **Each new restaurant website origin must be added on the API host before embedding the widget, or the widget is blocked.** |
| API docs | `/docs`, `/redoc`, `/openapi.json` return 404 unless `ENABLE_API_DOCS=1` (local dev only — never set on the live host). |
| Headers | CSP per surface (API JSON strict `default-src 'none'` + `frame-ancestors 'none'`; `/demo` same-origin with inline styles for the widget; `/widget.js` no frame denial so it stays embeddable), `X-Content-Type-Options: nosniff`, `Referrer-Policy: no-referrer`, `Permissions-Policy` (camera/mic/geo/payment off), `X-Frame-Options` DENY (API) / SAMEORIGIN (demo), `X-Request-ID` on every response. |
| Public API abuse | Per-IP rate limits (chat 30/min, orders/bookings 20/min, fetch 60/min), 64 KB body cap, strict Pydantic models, server-side price recalculation, idempotency keys. No CAPTCHA yet — add Turnstile before real order volume. |
| Admin login | PBKDF2-HMAC-SHA256 (600k iterations, per-user salt), role-based access (super admin / one-restaurant admin), 12+ character policy for new/changed passwords (existing logins keep working), lockout after 5 failed attempts for 15 minutes (persisted), timing-safe unknown-user handling. |
| MFA | Optional TOTP (RFC 6238, authenticator app) per admin: Admin Panel → Login security (MFA). Enrolment confirms a code before enabling; 8 one-time recovery codes (stored hashed, shown once); disabling needs password + code. |
| Secrets | API keys only in host environment variables / Streamlit Secrets. Never in code, GitHub, widget, or chat. `.env`, `data/admin_users.json`, `data/orders.json`, `data/bookings.json` are gitignored. |
| Logging | Structured JSON security events (`restaurant_ai.security`): auth success/failure/lockout/MFA, rate-limit, CORS rejection, order/booking created (IDs only), LLM provider errors (provider + status only). No passwords, keys, phone numbers, notes, or chat text; usernames are hashed. |
| Dependencies | Exact pins in `requirements.txt` / `requirements-api.txt`; CI runs tests + `pip-audit`; CodeQL (Python + JS); Dependabot weekly for pip + GitHub Actions. |

## Known limits (honest list)

- **Data storage is JSON files**, not a database. No encryption at rest, no
  per-record access control, Railway/Streamlit disks may be ephemeral and
  are not shared between the API and the Streamlit app. TOTP secrets live in
  the same gitignored admin file (0600 permissions) — acceptable for a demo,
  not for real restaurants. Move to Postgres (below) before real use.
- **No WAF.** Railway/GitHub Pages give no edge WAF. Decision needed from
  Dhruv: custom domain + Cloudflare free plan in front of the API/website
  (bot filtering + edge rate limit + headers for GitHub Pages). Until then
  app-level rate limits are the only layer.
- **No backups/restore yet** for orders/bookings/admin data (code is on
  GitHub). Plan below.
- **No CAPTCHA** on order/booking; spam is possible within rate limits.
- Rate limiting is in-memory per process and trusts `X-Forwarded-For`
  behind the host proxy; a shared store is needed if the API scales out.
- Account-level MFA (GitHub, Railway, Streamlit, Google) and revoking the
  previously exposed Groq key can only be done by Dhruv.

## Database + backup plan (before real restaurants)

1. **Postgres** (Railway Postgres or Supabase/Neon free tier): tables for
   restaurants, menu items, FAQs, admin users (password hash, TOTP secret
   encrypted with a host-held key), orders, bookings. Parameterised queries
   / ORM only — never string-format SQL. Least-privilege DB user; connection
   string only in host env vars.
2. **Migration**: one script reads the JSON files and inserts; keep JSON
   export as a fallback for one release.
3. **Backups**: scheduled encrypted export (`pg_dump` → age/gpg encryption →
   private storage Dhruv controls), retention 7 daily + 4 weekly, and a
   **restore test** into a scratch database before launch and quarterly.
4. **Monitoring**: free uptime monitor on `/health` + the website; alert to
   Dhruv. Ship the JSON security logs to the host log viewer / a free log
   service when volume grows.

## Reporting a problem

Tell Dhruv directly with: page/endpoint, what you sent, what happened,
screenshot if possible. Never send passwords or API keys in a report.
