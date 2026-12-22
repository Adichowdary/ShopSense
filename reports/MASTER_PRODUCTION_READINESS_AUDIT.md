# ShopSense – Master Production Readiness and System-Wide Hardening Audit

**Date:** 2026-12-22
**Repository:** `https://github.com/Adichowdary/ShopSense.git`
**Verified Commit:** `e59b0f18b04fa5a6669d8e0253dd1cc9c308781f` (+ local uncommitted Sprint 1 FastAPI auth security files `api/main.py`, `api/security.py`, `tests/test_fastapi_auth_security.py`)
**Test Baseline:** `383 passed in 18.40s` (`manage.py check`: `0` issues; `makemigrations --check`: no pending migrations)

---

## 1. Executive Summary

ShopSense is architecturally sound in its core Django marketplace safety (`select_for_update()` inventory locking, `OneToOneField` cart uniqueness, `django-axes` brute-force protection, CSRF, strict CSP, HSTS, and vendor/customer isolation). However, **it is NOT yet ready for real-money production launch** due to:
1. **Simulated payment & refund recording** (no real payment gateway or webhook signature verification).
2. **Uncommitted/undeployed FastAPI `/api/v1/auth/token` `AxesBackendRequestParameterRequired` fix** (`e59b0f1` on Render still lacks `api/security.py`).
3. **Production Redis still reporting `degraded` on `/system-status`**.
4. **Oregon ↔ Singapore cross-region latency** (`7.363s` combined login + homepage navigation on live Render).
5. **CSP-blocked inline `onerror` image handlers** in `product_card.html` + unhosted local `/media/` product images on staging.

---

## 2. Actual Architecture

- **Web Tier (`shopsense-web`):** Django 5.2 + Gunicorn + WhiteNoise (`config/settings.py`, 6 apps: `accounts`, `vendors`, `dashboard`, `catalog`, `orders`, `inventory`).
- **Analytics API (`shopsense-api`):** FastAPI 3.0 + Uvicorn (`api/main.py`, 7 routers + `/api/v1/auth/token` + `/api/health`).
- **Database:** Neon PostgreSQL (`ap-southeast-1`, `conn_max_age=60`, pooled SSL).
- **Cache:** Upstash Redis (`rediss://`, `django-redis==7.0.0`, `redis==8.2.0`, `ssl.CERT_REQUIRED`, `2s` timeouts, `IGNORE_EXCEPTIONS=True`).
- **Media & Static:** Cloudinary (`django-cloudinary-storage`) + WhiteNoise (`CompressedStaticFilesStorage`).

---

## 3. Audit Coverage

- **Static Security Scan:** `csrf_exempt` (`0`), wildcard CORS (`0`), raw SQL (only `SELECT 1` in `api/main.py:142` and `config/views.py:91`), `|safe` (only Django password help text in 2 templates), `ImageField`/upload validation.
- **Deploy Check:** `manage.py check --deploy` (6 warnings in local `.env` dev mode; overridden in `render.yaml` for production).
- **Performance Benchmark:** Local `n=20` warm P50/P95/P99 + SQL query counts across 10 Django & 2 FastAPI endpoints; live Render `5×` warm medians (`GET`, `POST`, `GET /`).
- **Playwright Responsive UI Audit:** `360x800`, `390x844`, `768x1024`, `1024x768`, `1440x900` on `/`, `/products/`, `/accounts/login/`.
- **Automated Tests:** `pytest tests/` (`383 passed in 18.40s`).

---

## 4. Critical Findings (`Confirmed Defects` & `Potential Risks`)

### `SS-CRIT-01` — Simulated Payment & Refund Processing (No Real Payment Gateway)
- **Severity:** Critical (**Confirmed Defect for real-money production**)
- **Affected File:** `orders/views.py:493-501` (`PlaceOrderView.post`)
- **Evidence:** `Payment.objects.create(..., status=Payment.Status.COMPLETED if payment_method != Payment.Method.COD else Payment.Status.PENDING)` marks non-COD payments `COMPLETED` immediately without gateway verification, idempotent payment intent, or webhook HMAC validation.
- **Actual Impact:** Cannot process real financial payments or automated gateway refunds safely.
- **Root Cause:** Project was built with simulated payment workflow for staging/evaluation.
- **Recommended Fix:** Integrate Razorpay/Stripe PaymentIntents + server-side webhook HMAC signature verification before transitioning `Payment.Status` to `COMPLETED` or `REFUNDED`.
- **Required Tests:** Webhook signature verification, replay/idempotency, failed payment rollback, and gateway refund confirmation tests.
- **Complexity:** High

### `SS-CRIT-02` — FastAPI `/api/v1/auth/token` Missing `request` for `AxesBackend` & Rate Limiting on Live `e59b0f1`
- **Severity:** Critical (**Confirmed Defect on live `e59b0f1`; fixed locally in Sprint 1 uncommitted `api/security.py` & `api/main.py`**)
- **Affected File:** `api/main.py:90-106` (`e59b0f1`)
- **Evidence:** `authenticate(username=..., password=...)` without `request=` raises `AxesBackendRequestParameterRequired` when `AXES_ENABLED=True`, and FastAPI lacks rate limiting.
- **Recommended Fix:** Commit, push, and deploy Sprint 1 (`api/security.py`, `api/main.py`, `tests/test_fastapi_auth_security.py`).
- **Required Tests:** `tests/test_fastapi_auth_security.py` (`10` tests, already passing locally).
- **Complexity:** Low (already implemented locally, awaiting approval to commit/deploy).

---

## 5. High-Priority Findings

### `SS-HIGH-01` — Live Production Redis `degraded` on `shopsense-web`
- **Severity:** High (**Confirmed Defect on live Render**)
- **Affected Config:** Render Environment `REDIS_URL`; `config/views.py:99-106`
- **Evidence:** Live `/system-status` returns `cache: {'status': 'degraded'}`; raw TLSv1.3 (`ssl.CERT_REQUIRED`) to `perfect-lemming-206336.upstash.io:6379` passed in `85.8 ms`; wrong password reproduced `{'status': 'degraded'}`.
- **Root Cause:** Incorrect `REDIS_URL` password/scheme in Render Environment; `IGNORE_EXCEPTIONS=True` masks the exact exception.
- **Recommended Fix:** Set valid `rediss://default:<REDIS_PASSWORD>@perfect-lemming-206336.upstash.io:6379` in Render; report sanitized exception class in `/system-status` and add Redis check to `/api/health`.
- **Required Tests:** Live `/system-status` `"cache": "healthy"` + Redis `PING`/`SET`/`GET`/`DELETE`.
- **Complexity:** Low

### `SS-HIGH-02` — Oregon ↔ Singapore Cross-Region Latency (`7.363s` Login Navigation)
- **Severity:** High (**Confirmed Performance Bottleneck; cross-region cause is Hypothesis backed by `53 ms` vs `200 ms` RTT profiling**)
- **Affected Infrastructure:** Render Oregon (`shopsense-web`, `shopsense-api`) vs Neon/Upstash Singapore (`ap-southeast-1`)
- **Evidence:** Live `POST /accounts/login/` = `4.499s` median + `GET /` = `2.965s` median (`7.363s` combined); locally against Neon Singapore (`53 ms` RTT) `POST` = `1.009s`, `GET /` = `1.066s–1.405s` (`python_render=27–34 ms`).
- **Recommended Fix:** Deploy Render services in **Singapore** per `reports/SINGAPORE_MIGRATION_PLAN.md`.
- **Required Tests:** 5× warm median benchmark comparison on isolated Neon staging branch.
- **Complexity:** Medium

### `SS-HIGH-03` — Vendor Dashboard Executes `31` SQL Queries per Load
- **Severity:** High (**Confirmed Performance Bottleneck**)
- **Affected File:** `vendors/views.py` (`VendorDashboardView`)
- **Evidence:** `audit_sprint_perf.py` measured `31` queries (`P50=22.4 ms` local SQLite, projected `~6s+` over Oregon ↔ Singapore).
- **Recommended Fix:** Consolidate separate count/sum queries into single-pass conditional `aggregate(Count(..., filter=Q(...)))` queries.
- **Required Tests:** `assertNumQueries(<= 12)` + `tests/test_vendors.py` + `tests/test_vendor_portal_upgrade.py`.
- **Complexity:** Medium

### `SS-HIGH-04` — Inline `onerror` Handler Blocked by Strict CSP (`product_card.html`)
- **Severity:** High (**Confirmed Defect**)
- **Affected File:** `templates/storefront/partials/product_card.html:7`
- **Evidence:** Playwright Chrome audit logged `Executing inline event handler violates the following Content Security Policy directive 'script-src 'self' ...'`.
- **Actual Impact:** Broken product images fail to switch to the fallback package icon because CSP blocks the inline `onerror="..."` JS.
- **Root Cause:** Inline DOM event attribute violates `django-csp` `script-src` without `'unsafe-inline'`.
- **Recommended Fix:** Move image `error` fallback listener into an external static JS file (`static/js/storefront.js`) using event delegation/capture.
- **Required Tests:** Playwright check verifying `0` CSP console errors and visible `.product-card-fallback` on 404 image.
- **Complexity:** Low

---

## 6. Medium-Priority Findings

### `SS-MED-01` — Unhosted Local `/media/` Product Images on Render Staging
- **Severity:** Medium (**Confirmed Defect on staging**)
- **Affected Area:** `catalog/management/commands/import_demo_marketplace_data.py` & Render `shopsense-web`
- **Evidence:** Playwright audit on local server / unconfigured media showed `404` on `/media/products/...`; Render `DEBUG=False` does not serve local `/media/` files unless uploaded to Cloudinary.
- **Recommended Fix:** Re-run demo image upload/sync with Cloudinary credentials configured, or use Cloudinary URLs/static fallback.
- **Complexity:** Low

### `SS-MED-02` — Optional `checkout_token` Idempotency Check (`orders/views.py:304-308`)
- **Severity:** Medium (**Potential Risk**)
- **Evidence:** `if submitted_token and submitted_token != session_token:` skips validation if `checkout_token` is omitted by a custom client (though `Cart` row-locking protects single-cart double submits).
- **Recommended Fix:** Require `checkout_token` on all `PlaceOrderView` POSTs and render it in `CheckoutView`.
- **Complexity:** Low

### `SS-MED-03` — Missing Composite Indexes on Hot Catalog & OrderItem Queries
- **Severity:** Medium (**Potential Risk at 100k+ rows**)
- **Affected Files:** `catalog/models.py`, `orders/models.py`
- **Recommended Fix:** Add composite indexes on `Product(status, is_featured, -created_at)` and `OrderItem(vendor, status)`.
- **Complexity:** Low

### `SS-MED-04` — `SESSION_SAVE_EVERY_REQUEST=True` Writes DB on Every `GET`
- **Severity:** Medium (**Confirmed Trade-off**)
- **Affected File:** `config/settings.py:323`
- **Evidence:** Every authenticated `GET /` executes `BEGIN` + `UPDATE django_session` + `COMMIT` (3 statements).
- **Recommended Fix:** Keep for strict 1-hour sliding idle timeout while co-locating DB in Singapore, or switch `SESSION_ENGINE` to `cached_db` once Redis is verified healthy.
- **Complexity:** Low

---

## 7. Low-Priority Findings

- **`SS-LOW-01`:** Unpinned upper bounds in `requirements.txt` (`>=` without lockfile) and `pip-audit` not in CI.
- **`SS-LOW-02`:** Unused `deal_products` queryset in `catalog/storefront_views.py:92` (lazy, `0` SQL cost, dead context key).
- **`SS-LOW-03`:** `config/settings.py` `DEBUG=False` local `.env` lacks production HSTS/SSL/SECRET_KEY values (safe locally; overridden in `render.yaml`).

---

## 8. Security, Database, Performance, Business Logic, Deployment & UX Summary

- **Security:** `0` SQLi, `0` `csrf_exempt`, `0` wildcard CORS, strong PBKDF2 + `django-axes` + HMAC-SHA256 FastAPI tokens (once Sprint 1 is committed/deployed).
- **Database:** `transaction.atomic()` + `select_for_update()` on `Cart` & `Inventory` verified; `OneToOneField` prevents duplicate carts; `383` tests pass.
- **Frontend/UX:** `0` horizontal overflow and `0` uncaught `pageerror` across `360px`, `390px`, `768px`, `1024px`, `1440px` on `/`, `/products/`, `/accounts/login/`.
- **Unverified Assumptions:** Live Redis `PING`/`SET`/`GET`/`DELETE` inside Render containers remains **unverified** until `REDIS_URL` is corrected and checked from Render; real payment gateway webhooks are not implemented.

---

## 9. Production Readiness Assessment

- **Staging / Demo / Internship Evaluation:** **READY** (with `SS-HIGH-01` Redis URL fix and Sprint 1 FastAPI auth commit).
- **Real-Money Commercial Production:** **NOT READY** until `SS-CRIT-01` (real payment gateway + webhook verification), `SS-CRIT-02` (deploy Sprint 1), `SS-HIGH-01` (healthy Redis), and `SS-HIGH-02` (Singapore region co-location) are completed.

---

## 10. Top 10 Issues in Priority Order

1. **`SS-CRIT-01`** — Replace simulated `Payment` recording with real payment gateway + webhook HMAC verification (`orders/views.py:493-501`).
2. **`SS-CRIT-02`** — Commit & deploy Sprint 1 FastAPI `/api/v1/auth/token` `AxesBackend` request bridge + rate limiting (`api/main.py`, `api/security.py`).
3. **`SS-HIGH-01`** — Fix `REDIS_URL` on Render (`shopsense-web` & `shopsense-api`) and expose safe Redis error class in `/system-status` + `/api/health`.
4. **`SS-HIGH-02`** — Co-locate Render services in Singapore (`ap-southeast-1`) to eliminate Oregon ↔ Singapore DB RTT.
5. **`SS-HIGH-03`** — Reduce `/vendors/dashboard/` from `31` SQL queries to `<= 12` via conditional aggregation (`vendors/views.py`).
6. **`SS-HIGH-04`** — Replace inline `onerror="..."` in `templates/storefront/partials/product_card.html:7` with external CSP-compliant JS.
7. **`SS-MED-01`** — Ensure demo/catalog product images use valid Cloudinary URLs on Render staging (`404` on local `/media/`).
8. **`SS-MED-02`** — Enforce `checkout_token` presence on `PlaceOrderView` (`orders/views.py:304-308`).
9. **`SS-MED-03`** — Add composite DB indexes on `Product(status, is_featured, -created_at)` and `OrderItem(vendor, status)`.
10. **`SS-MED-04`** — Evaluate `cached_db` session engine once Redis is verified healthy (`config/settings.py`).
