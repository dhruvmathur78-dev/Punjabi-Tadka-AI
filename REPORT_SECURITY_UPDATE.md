# Report — Restaurant AI Security Update

**Status: LOCAL ONLY.** Built 27 Dec 2026 from the 27 Dec security audit
(Restaurant AI section). Not pushed to GitHub, not deployed. Live site/API
still behave as before until Dhruv checks this report and says OK.
No API keys were used or needed.

## What was done, how, and with what

All changes are in `~/workspace/projects/restaurant-ai-update1`, standard
library + existing FastAPI/Streamlit only — no new runtime dependency.

1. **CORS restricted** (`restaurant_ai/api_security.py`, `api.py`)
   Default allow-list is now `https://dhruvmathur78-dev.github.io` plus
   localhost/127.0.0.1 dev origins (ports 8000/8501/3000/5173), never `*`.
   `ALLOWED_ORIGINS` on the host overrides it; a `*` entry is ignored with a
   logged warning, and a star-only value falls back to the safe default.
   ⚠️ Embedding on any *other* restaurant website now requires adding that
   exact origin to `ALLOWED_ORIGINS` first — documented in README,
   DEPLOYMENT, `.env.example`, and the Admin Panel embed-code caption.
2. **API docs off in production** (`api.py`)
   `/docs`, `/redoc`, `/openapi.json` are disabled (404) unless
   `ENABLE_API_DOCS=1` — local dev only. `/health` reports docs as disabled.
3. **Security headers** (`api_security.security_headers`, middleware in `api.py`)
   CSP tuned per surface: API JSON strict (`default-src 'none'`,
   `frame-ancestors 'none'`, X-Frame-Options DENY); `/demo` same-origin
   (`script-src 'self'`, inline styles allowed because the widget injects
   them, SAMEORIGIN); `/widget.js` gets no frame denial and
   `Cross-Origin-Resource-Policy: cross-origin` so it stays embeddable.
   Plus nosniff, `Referrer-Policy: no-referrer`, `Permissions-Policy`
   (camera/mic/geo/payment/usb off), COOP same-origin, HSTS only on HTTPS
   or `ENVIRONMENT=production`, and an `X-Request-ID` per response.
4. **Admin login lockout + password policy** (`restaurant_ai/auth.py`, `main.py`)
   5 failed attempts → login locked 15 minutes, persisted in the gitignored
   `data/admin_users.json` (the UI now saves users after every attempt),
   reset on success, correct password refused while locked, unknown users
   still cost a full hash check (timing-safe). New/changed passwords need
   12+ characters; **existing shorter passwords still log in**.
5. **Optional TOTP MFA** (`restaurant_ai/totp.py`, `auth.py`, `main.py`)
   Full implementation, stdlib RFC 6238: Admin Panel → Login security (MFA)
   → Start setup (secret + otpauth URI to add to Google Authenticator /
   Authy / 1Password) → confirm a 6-digit code → MFA on, 8 one-time
   recovery codes shown once (stored only as PBKDF2 hashes). Login then
   requires password + code (or a recovery code, consumed on use).
   Disabling needs password + valid code. Enrolment cannot lock anyone out
   before confirmation. Caveat: the TOTP secret is stored in the gitignored
   admin file (0600) — encryption at rest needs the database/KMS step.
6. **CI / scanning** (`.github/workflows/tests.yml`, `codeql.yml`,
   `.github/dependabot.yml`)
   Tests workflow now also runs `pip-audit` on both requirements files and
   has least-privilege permissions. CodeQL for Python + JavaScript on
   push/PR/weekly. Dependabot weekly for pip + GitHub Actions.
   ⚠️ Known issue: the GitHub connector cannot push workflow files (403 in
   Dec). The workflows are in the zip; after OK they may need to be added
   via the GitHub website by Dhruv (one-time), or a push route with
   workflow permission.
7. **Structured security logging** (`restaurant_ai/security_log.py`)
   JSON-lines events on logger `restaurant_ai.security`: auth
   success/failure/lockout/MFA enable/disable/recovery-code use (username
   hashed), rate-limit exceeded, CORS origin rejected, order/booking
   created (IDs only), LLM provider errors (provider + HTTP status only —
   the old free-text log that could echo provider detail is gone). Secret/
   PII-looking fields are dropped automatically.
8. **Dependency pinning** (`requirements.txt`, `requirements-api.txt`)
   Exact pins, Python 3.12: `fastapi==0.169.0`, `uvicorn==0.58.0`,
   `streamlit==1.69.0`, `pandas==3.1.2` (current on 27 Dec 2026; older
   pins had known CVEs). `pip-audit`: API requirements clean; Streamlit
   requirements show 1 transitive Pillow advisory (GHSA-rr9w-vmjp-9cg9)
   with no fix version yet — Dependabot will PR when one exists.
9. **Docs** — new `SECURITY.md` (protections, honest limits, DB/backup/
   monitoring plan), README/DEPLOYMENT/`.env.example`/`render.yaml`
   updated (no more “start with `*`”, `ENVIRONMENT=production`, docs 404
   check, MFA step). API version 0.7.0.

## 10-point audit mapping

| # | Point | Before | After this update (local) |
|---|---|---|---|
| 1 | HTTPS+TLS | ✅ host-managed | ✅ + HSTS from the API itself |
| 2 | WAF | ❌ | ❌ still — needs Dhruv's custom-domain + Cloudflare decision |
| 3 | Login/MFA/RBAC | 🟡 no MFA/lockout, 8-char | ✅ lockout, 12-char policy, optional TOTP MFA (account MFA still Dhruv) |
| 4 | Input validation/SQLi | ✅ | ✅ unchanged (DB later: parameterised queries only) |
| 5 | Output encoding + CSP | 🟡 no CSP | ✅ CSP + Permissions-Policy on API/demo/widget |
| 6 | Secure APIs | 🟡 CORS `*`, docs public | ✅ CORS allow-list, docs off; CAPTCHA still pending |
| 7 | SAST/DAST/deps | ❌ | ✅ CI tests+pip-audit, CodeQL, Dependabot, pinned deps (workflow push caveat) |
| 8 | Secure server + DB | 🟡 JSON files | 🟡 unchanged — Postgres plan in SECURITY.md, needed before real restaurants |
| 9 | Logging/monitoring | ❌ | 🟡 structured security logs; uptime monitor still to set up (free, Dhruv account) |
| 10 | Backups + restore | ❌ | ❌ plan written; encrypted backup + restore test with the DB step |

## Tests / verification

- **92 tests passed** (75 before + 17 new in `tests/test_security_update.py`:
  CORS defaults/star handling, docs flag, headers per surface, lockout
  lifecycle, 12-char policy + legacy login, RFC 6238 vector, MFA
  enrol/login/recovery-once/disable, log redaction, pinning/CI presence).
- `node --check widget/restaurant-ai-widget.js` OK.
- Real API runtime check in a throwaway venv with the pinned
  FastAPI/Uvicorn: `/health` 200, `/docs`+`/redoc`+`/openapi.json` 404,
  `/demo`+`/widget.js` 200 with the new headers, CORS preflight 200 for the
  live website origin and 400 for an evil origin, menu still 141 items.
- `pip-audit` run (results above). Secret scan clean (see below).
- Not run: Streamlit AppTest with the new Streamlit/pandas pins (local disk
  limit during install) — `main.py` is syntax-checked and auth logic is
  unit-tested; first Streamlit deploy should be watched. No live order/
  booking was created.

## Dhruv-last steps (only you can do these)

1. Check this report + preview → say OK → then GitHub push + Railway deploy
   (report-then-OK rule). Workflow files may need adding via GitHub website.
2. On Railway set `ENVIRONMENT=production`; confirm `ALLOWED_ORIGINS` is
   exactly `https://dhruvmathur78-dev.github.io`; do **not** set
   `ENABLE_API_DOCS`. After deploy: `/docs` should 404, widget still loads
   on the website (hard refresh), chat/order/booking still work.
3. Revoke the previously exposed Groq key in the Groq console (still
   unconfirmed) and turn on MFA for GitHub/Railway/Streamlit/Google.
4. In Admin Panel, turn on MFA for your admin login and save recovery codes
   privately. Change any admin password shorter than 12 characters.
5. Decisions: custom domain + Cloudflare WAF; Postgres + encrypted backups
   before real restaurants; Turnstile CAPTCHA before real order volume;
   free uptime monitor on `/health`.

## Local vs live

Local: everything above. Live: unchanged (CORS still whatever Railway env
has, `/docs` still public, no lockout/MFA/headers beyond the old three)
until the OK + push + deploy in step 1.
