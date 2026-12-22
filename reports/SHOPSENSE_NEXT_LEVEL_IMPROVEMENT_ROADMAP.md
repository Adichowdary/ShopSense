# ShopSense – Reliability, Security & Performance Improvement Roadmap

**Date:** 2026-12-22
**Repository:** `https://github.com/Adichowdary/ShopSense.git` (`e59b0f1`)
**Scope:** Infrastructure, Performance, Security, and Reliability Audit (Read-Only)

---

## Executive Benchmark Summary (Measured Locally, `n=20` warm runs)

| Endpoint | Queries (Median) | P50 | P95 | P99 |
| :--- | :---: | :---: | :---: | :---: |
| `GET /accounts/login/` | `0` | `2.1 ms` | `2.2 ms` | `2.6 ms` |
| `GET /` (authenticated homepage) | `13` | `23.0 ms` | `24.1 ms` | `24.9 ms` |
| `GET /products/` | `10` | `19.0 ms` | `19.6 ms` | `21.9 ms` |
| `GET /products/<pk>/` | `18` | `17.4 ms` | `18.1 ms` | `18.2 ms` |
| `GET /orders/cart/` | `10` | `12.4 ms` | `13.6 ms` | `14.6 ms` |
| `GET /orders/checkout/` | `14` | `13.9 ms` | `14.3 ms` | `14.5 ms` |
| **`GET /vendors/dashboard/`** | **`31`** | `22.4 ms` | `23.0 ms` | `23.5 ms` |
| `GET /dashboard/` | `17` | `18.0 ms` | `18.5 ms` | `18.5 ms` |
| `GET /dashboard/bi/` | `23` | `24.9 ms` | `25.6 ms` | `25.8 ms` |
| `API /api/health` | `1` | `5.3 ms` | `6.3 ms` | `48.7 ms` |

Live Render Oregon Baseline (Measured): `POST /accounts/login/` = `4.499s` median, `GET /` = `2.965s` median, Combined = `7.363s`, `/system-status` `cache = degraded`.

---

## Improvement Roadmap (Classified by Risk & Priority)

### 1. [CRITICAL] Fix `POST /api/v1/auth/token` `AxesBackendRequestParameterRequired` & Missing Rate Limiting (`api/main.py`)
1. **Current behavior:** `issue_token()` calls `authenticate(username=credentials.email, password=credentials.password)` without a Django `HttpRequest`, and FastAPI has no rate limiting on `/api/v1/auth/token`.
2. **Evidence & measurement:** `api/main.py` line 94; `AxesStandaloneBackend.authenticate()` raises `AxesBackendRequestParameterRequired` when `AXES_ENABLED=True` (production) and `request=None` is passed.
3. **Root cause:** `config/settings.py` places `axes.backends.AxesStandaloneBackend` first in `AUTHENTICATION_BACKENDS`, but FastAPI bypasses Django's `AxesMiddleware` and passes no `request`.
4. **Business impact:** Production FastAPI token issuance fails with 500 or lacks brute-force protection.
5. **Recommended solution:** Build a lightweight `HttpRequest` wrapper from FastAPI `Request` (passing client IP & headers) or use Django `ModelBackend` + Redis/sliding-window rate limiting (`5 req/min` per IP/email) on `/api/v1/auth/token`.
6. **Risk level:** **Critical**
7. **Priority:** **P0 (Immediate)**
8. **Test strategy:** Add FastAPI `TestClient` test with `AXES_ENABLED=True` verifying valid token issuance, invalid credential `401`, and rate-limit `429`.
9. **Expected improvement:** Restores 100% production FastAPI token auth reliability + brute-force protection.

---

### 2. [HIGH] Fix Production `REDIS_URL` & Enhance `/system-status` + `/api/health` Redis Diagnostics
1. **Current behavior:** `shopsense-web` `/system-status` reports `cache: {"status": "degraded"}` while top-level HTTP status stays `200` (`"healthy"`). `shopsense-api` `/api/health` does not check Redis at all.
2. **Evidence & measurement:** Live `/system-status` returned `{'status': 'degraded'}` with no `"error"` field; raw TLSv1.3 (`ssl.CERT_REQUIRED`) to `perfect-lemming-206336.upstash.io:6379` succeeded in `85.8 ms`; invalid password reproduced `{'status': 'degraded'}`.
3. **Root cause:** Render `REDIS_URL` likely has incorrect Redis password/scheme, and `IGNORE_EXCEPTIONS=True` masks the exact failure reason (`AuthenticationError` vs `TimeoutError`).
4. **Business impact:** BI/KPI caching and cache invalidation are non-functional in production; monitoring misses Redis outages because `/system-status` returns `200`.
5. **Recommended solution:** Set valid `rediss://default:<REDIS_PASSWORD>@perfect-lemming-206336.upstash.io:6379` in Render Environment for both services; update `system_status` to catch/report exception class names safely (without secrets) and add Redis check to `/api/health`.
6. **Risk level:** **High**
7. **Priority:** **P1**
8. **Test strategy:** Verify `/system-status` returns `"cache": {"status": "healthy"}` live and test unreachable Redis fallback returns `200` with sanitized error class.
9. **Expected improvement:** Enables Upstash Redis caching (`analytics`, KPIs, `SiteSettings`) and accurate observability.

---

### 3. [HIGH] Co-Locate Render Services in Singapore (`ap-southeast-1`)
1. **Current behavior:** Render services run in **Oregon (US West)** while Neon PostgreSQL and Upstash Redis run in **Singapore (`ap-southeast-1`)**.
2. **Evidence & measurement:** Locally against Neon Singapore (`53 ms` DB RTT), `GET /` (`13` queries) takes `1.066s–1,405s` (`python_render=27–34 ms`) and `POST /accounts/login/` (`14` queries) takes `1.009s`. On live Render Oregon, the same requests take `2.965s` and `4.499s` (`7.363s` combined).
3. **Root cause:** ~180–220 ms trans-Pacific RTT × ~23–25 synchronous SQL queries per login navigation.
4. **Business impact:** 7.4s login navigation degrades conversion and UX across all portals (especially Vendor Dashboard at `31` queries).
5. **Recommended solution:** Deploy `shopsense-web-sg` and `shopsense-api-sg` in Render **Singapore** per `reports/SINGAPORE_MIGRATION_PLAN.md`, keeping Oregon as rollback standby.
6. **Risk level:** **High**
7. **Priority:** **P1**
8. **Test strategy:** 5× warm median benchmark comparison (`POST`, `GET /`, `/vendors/dashboard/`, `/api/health`) on an isolated Neon staging branch before cutover.
9. **Expected improvement:** `70–80%` reduction in live `POST` + `GET /` latency (`7.363s` → `~1.5s–2.0s`).

---

### 4. [HIGH] Optimize Vendor Dashboard Query Count (`31` → `<= 12` Queries)
1. **Current behavior:** `GET /vendors/dashboard/` executes **`31` SQL queries** per page load (highest query count of any portal).
2. **Evidence & measurement:** `audit_sprint_perf.py` measured `queries=31` (`P50=22.4 ms` on SQLite, ~`6s+` projected over Oregon ↔ Singapore RTT).
3. **Root cause:** Multiple separate aggregate/count/list queries on `Product`, `OrderItem`, `Inventory`, and `StockMovement` instead of combined conditional aggregation (`Count(..., filter=Q(...))`, `Sum(..., filter=Q(...))`).
4. **Business impact:** Slowest authenticated dashboard for vendors under cross-region latency or high concurrency.
5. **Recommended solution:** Consolidate vendor KPI aggregations into single-pass conditional `aggregate()` queries and add `select_related`/`only` on recent order items.
6. **Risk level:** **Medium** (internal query refactor, no schema change)
7. **Priority:** **P1**
8. **Test strategy:** `tests/test_vendors.py`, `tests/test_vendor_portal_upgrade.py`, `tests/test_checkout_and_order_sync.py`, plus `assertNumQueries` regression test.
9. **Expected improvement:** `50–60%` fewer DB round-trips on `/vendors/dashboard/`.

---

### 5. [MEDIUM] Add Composite Database Indexes & Idempotency Key Cleanup / Enforcement on Checkout
1. **Current behavior:** `OrderItem` / `Product` / `Inventory` queries filter frequently on `(vendor, status)`, `(status, is_featured, -created_at)`, and `(cart__user)`; checkout uses an optional idempotency token.
2. **Evidence & measurement:** `GET /products/<pk>/` executes `18` queries; `GET /orders/checkout/` executes `14` queries; `orders/views.py` line 304 notes optional idempotency token.
3. **Root cause:** Missing composite indexes for hot storefront/vendor filter+sort paths and optional (rather than always-present) form idempotency token.
4. **Business impact:** Slower catalog/dashboard queries at 100k+ rows and risk of duplicate orders if a user double-submits without JS token generation.
5. **Recommended solution:** Add targeted `Meta.indexes` migrations on `Product(status, is_featured, -created_at)` and `OrderItem(vendor, status)`, and always render a server-generated one-time checkout token in `CheckoutView`.
6. **Risk level:** **Medium**
7. **Priority:** **P2**
8. **Test strategy:** `tests/test_checkout_and_order_sync.py`, `tests/test_workflows_and_consistency.py`, `makemigrations --check`.
9. **Expected improvement:** Faster index-only catalog scans at scale and guaranteed duplicate-order prevention.

---

### 6. [LOW] Dependency Hygiene & Static/Media Resilience
1. **Current behavior:** `requirements.txt` uses open `>=` upper bounds (e.g., `Django>=5.2,<5.3`, `fastapi>=0.115.0`); `Dockerfile` runs `collectstatic` on boot.
2. **Evidence & measurement:** `requirements.txt` inspection; `pip-audit` not installed in `.venv`.
3. **Root cause:** Unpinned upper bounds can pull breaking minor/major upgrades on rebuild (as seen earlier with Python 3.14 wheel changes).
4. **Business impact:** Low immediate risk, moderate long-term build reproducibility risk.
5. **Recommended solution:** Generate a lockfile (`pip-compile` / `requirements.lock`) and run `pip-audit` in CI.
6. **Risk level:** **Low**
7. **Priority:** **P3**
8. **Test strategy:** CI Docker build + full `pytest` suite.
9. **Expected improvement:** Deterministic builds and automated CVE alerting.
