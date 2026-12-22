# ShopSense – Singapore Infrastructure Migration Plan

**Date:** 2026-12-22
**Target GitHub Commit:** `e59b0f18b04fa5a6669d8e0253dd1cc9c308781f` (`e59b0f1`)
**Current Render Region:** Oregon (US West)
**Target Render Region:** Singapore (`singapore`, co-located with Neon `ap-southeast-1` & Upstash `ap-southeast-1`)

---

## 1. Phase 1 – Independent Redis Verification Plan

Before migrating or cutting over, verify Redis connectivity independently for **both** `shopsense-web` and `shopsense-api` (since `/api/health` only checks PostgreSQL `SELECT 1`, and `/system-status` returns top-level `200` even when `cache` is `degraded`):

1. **Configuration Check (Redacted):**
   - Confirm `REDIS_URL` is set in each service's Render Environment, starts with `rediss://` (TLS), points to `perfect-lemming-206336.upstash.io:6379`, and uses the standard Redis `default` password from Upstash **Details** (not `UPSTASH_REDIS_REST_TOKEN`).
2. **TLS & Auth Verification (No Credentials Printed):**
   - Run a one-off Python check inside the target environment (or against the same `REDIS_URL` locally via env var) using `django_redis.get_redis_connection('default')` (which enforces `ssl.CERT_REQUIRED`, hostname verification, `socket_connect_timeout=2`, `socket_timeout=2`):
     - `PING` → must return `True`.
     - `SET` temporary namespaced key `shopsense:diag:ping:<uuid>` with `ex=15` → `GET` must return exact value → `DELETE` key and verify removal.
3. **Safe Error Reporting:**
   - Log only pass/fail status, latency (ms), and exception class name (`AuthenticationError`, `TimeoutError`, `SSLError`) — never log `REDIS_URL`, passwords, or key contents.
4. **Live Endpoint Confirmation:**
   - Confirm `https://<web-host>/system-status` returns `"cache": {"status": "healthy"}`.

---

## 2. Phase 2 – Proposed Singapore Deployment Architecture

Deploy **two new parallel Render Free Docker services** in **Singapore** while keeping the existing Oregon services (`shopsense-web`, `shopsense-api`) completely untouched:

```text
Users (India / APAC)
   │
   ├──▶ Render Singapore: shopsense-web-sg (Docker, Free, Gunicorn + WhiteNoise)
   │       ├──▶ Neon PostgreSQL (aws-ap-southeast-1, Singapore, pooled SSL)
   │       ├──▶ Upstash Redis (ap-southeast-1, Singapore, rediss:// TLS)
   │       └──▶ Cloudinary (Media storage)
   │
   └──▶ Render Singapore: shopsense-api-sg (Docker, Free, Uvicorn + FastAPI)
           ├──▶ Neon PostgreSQL (aws-ap-southeast-1, Singapore, pooled SSL)
           └──▶ Upstash Redis (ap-southeast-1, Singapore, rediss:// TLS)
```

*(Note: Render does not allow changing an existing service's region in-place. Creating `shopsense-web-sg` and `shopsense-api-sg` in Singapore preserves Oregon as an instant fallback.)*

---

## 3. Phase 3 – Migration Compatibility Audit

| Component | Current Implementation | Singapore Migration Requirement |
| :--- | :--- | :--- |
| **`render.yaml`** | Does not specify `region:` (defaults to Oregon). | Either create `shopsense-web-sg` & `shopsense-api-sg` manually in Render Singapore, or add `region: singapore` in a new Blueprint when approved. |
| **`Dockerfile`** | Multi-stage `python:3.14-slim`, non-root `shopsense` user, `HEALTHCHECK` on `/system-status`. | **100% compatible** — no changes needed. |
| **Start Commands** | Web: `migrate --noinput && collectstatic --noinput && gunicorn`; API: `python -m api.start`. | **100% compatible** (reads `$PORT` dynamically). |
| **Database Migrations** | Auto-runs `manage.py migrate --noinput` on `shopsense-web` boot. | **Compatible** — verify target branch before first boot. |
| **Static Files** | WhiteNoise `CompressedStaticFilesStorage` (`/app/staticfiles`). | **Compatible** — zero external object store needed for static assets. |
| **Cloudinary** | Configured via `CLOUDINARY_CLOUD_NAME`, `CLOUDINARY_API_KEY`, `CLOUDINARY_API_SECRET`. | **Compatible** — copy the 3 values directly into the Singapore web service. |
| **Hosts, CSRF & CORS** | `ALLOWED_HOSTS`, `CSRF_TRUSTED_ORIGINS`, `FASTAPI_PUBLIC_URL`, `FASTAPI_CORS_ORIGINS`. | **Must update** to the new `shopsense-web-sg` and `shopsense-api-sg` `*.onrender.com` hostnames. |
| **Sessions & Cookies** | DB-backed sessions (`SESSION_SAVE_EVERY_REQUEST=True`), `SESSION_COOKIE_SECURE=True`, `CSRF_COOKIE_SECURE=True`, `Lax`. | **Compatible** over Render HTTPS. |
| **Redis** | `django-redis==7.0.0`, `redis==8.2.0`, `ssl.CERT_REQUIRED`, `2s` timeouts, `IGNORE_EXCEPTIONS=True`. | **Compatible** once valid `rediss://` `REDIS_URL` is set. |
| **API Auth** | Independent `SECRET_KEY` per service + shared `FASTAPI_API_KEY`. | Generate a fresh `SECRET_KEY` for each new service; keep `ALLOW_DEV_USER_EMAIL_AUTH=False`. |
| **Background Tasks** | None (no Celery/Beat/worker processes in `render.yaml`). | No extra worker services required. |

**Required Environment Variables for Singapore Services (No Secrets Printed):**
- **Both services:** `ENVIRONMENT=production`, `DEBUG=False`, `SECRET_KEY` (unique per service), `ALLOWED_HOSTS`, `DATABASE_URL` (pooled Neon SSL), `DB_SSLMODE_REQUIRE=True`, `REDIS_URL` (`rediss://...`), `ALLOW_DEV_USER_EMAIL_AUTH=False`.
- **`shopsense-web-sg` only:** `CSRF_TRUSTED_ORIGINS`, `FASTAPI_PUBLIC_URL`, `CLOUDINARY_CLOUD_NAME`, `CLOUDINARY_API_KEY`, `CLOUDINARY_API_SECRET`, `SECURE_SSL_REDIRECT=True`, `SESSION_COOKIE_SECURE=True`, `CSRF_COOKIE_SECURE=True`, `SECURE_HSTS_SECONDS=31536000`, `SECURE_HSTS_INCLUDE_SUBDOMAINS=True`, `SECURE_HSTS_PRELOAD=True`, `AXES_FAILURE_LIMIT=5`, `AXES_COOLOFF_TIME=1`, `AXES_LOCKOUT_TEMPLATE=accounts/lockout.html`.
- **`shopsense-api-sg` only:** `FASTAPI_CORS_ORIGINS`, `FASTAPI_API_KEY`, `API_TOKEN_TTL_SECONDS=3600`, `AXES_LOCKOUT_TEMPLATE=accounts/lockout.html`.

---

## 4. Phase 4 – Safe Isolated Testing Strategy

1. **Database Isolation:** Point the new Singapore services **only** to an isolated Neon test/staging branch (e.g., `br-jolly-sun-biicgdt7` or a dedicated `sg-test` child branch) — **never** let test runs write to production customer data (`Default` branch).
2. **End-to-End Functional Checklist:**
   - Customer registration & login (`django-axes` lockout + CSRF rotation intact)
   - Role isolation (Customer, Vendor, Admin portals)
   - Product browsing & Cloudinary/local images
   - Cart (`cart_context` `SUM(quantity)`), Checkout address validation, atomic `select_for_update()` inventory locking, order creation, order cancellation & inventory restoration, payment record creation
   - Admin & Vendor dashboards (order sync, multi-vendor isolation)
   - Redis health (`/system-status` → `"cache": {"status": "healthy"}`)
   - FastAPI `/api/health`, `/docs`, and signed token analytics endpoints

---

## 5. Phase 5 – Oregon vs. Singapore Performance Comparison Plan

Run identical sequential + concurrent tests against **Oregon** (`shopsense-web.onrender.com`) and **Singapore** (`shopsense-web-sg.onrender.com`):

| Metric | Measurement Method | Expected Impact |
| :--- | :--- | :--- |
| **DB RTT (`SELECT 1`)** | In-region / `/system-status` timing | ~`180–220 ms` (Oregon) → ~`1–5 ms` (Singapore) |
| **Login `GET` (5× warm median)** | `NoRedirect` HTTPS probe | Baseline `0.345s` → lower client RTT from India |
| **Login `POST` to `302` (5× warm median)** | `NoRedirect` HTTPS probe | Baseline `4.499s` → expected ~`1.0s–1.5s` |
| **Homepage `GET /` (5× warm median)** | Authenticated `NoRedirect` probe | Baseline `2.965s` → expected ~`0.4s–0.5s` |
| **Combined Navigation (`POST` + `GET /`)** | Sum of `POST` + 1st `GET /` | Baseline `7.363s` → expected ~`1.5s–2.0s` |
| **FastAPI `/api/health`** | `X-Process-Time-Ms` + total RTT | Faster DB `SELECT 1` & analytics queries |
| **Cold Start** | First request after 15+ min idle | Document Render Free wake-up time (~13–50s) |
| **Concurrency** | Controlled Locust/async burst (5–10 users) | Verify no connection-pool exhaustion or overselling |

---

## 6. Phase 6 – Zero-Data-Loss Rollback Strategy

1. **Keep Oregon Running Untouched:** Do not delete, suspend, or modify `shopsense-web` (`srv-dcl92hl9el5s73dvv0jg`) or `shopsense-api` (`srv-dcl92hl9el5s73dvv0j0`) in Oregon during Singapore rollout.
2. **Gate Before Cutover:** Do not switch any user-facing links, README links, or custom domains to Singapore until **all** Phase 4 functional tests and Phase 5 performance benchmarks pass.
3. **Instant Rollback:** Because both deployments share the exact same PostgreSQL schema/data model and no destructive migrations are run, rolling back is instantaneous — simply point links/DNS back to `https://shopsense-web.onrender.com` and `https://shopsense-api-s6w8.onrender.com` with **zero data loss**.
4. **Decommission Oregon Only After Stability:** Keep Oregon as a warm standby for at least 48–72 hours after cutover before retiring it.
