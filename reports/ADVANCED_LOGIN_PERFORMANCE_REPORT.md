# ShopSense – Advanced Login Performance Investigation Report

**Date:** 2026-12-22
**Target:** `https://shopsense-web.onrender.com/accounts/login/`
**Live Commit Tested:** `c0c73be` (`perf: optimize login flow and add secure Redis connection timeouts`)
**Deployment Status of Local Optimization:** Local only — **not yet deployed** to Render. The live `7.629s` login navigation has **not** been fixed in production.

---

## 1. Separated Live Timing Measurements (Render)

Measured externally using `NoRedirect` (`scratch/measure_split_login.py`) against `https://shopsense-web.onrender.com` while warm:

| Stage | Live Measured Duration | Status / Notes |
| :--- | :--- | :--- |
| **1. `GET /accounts/login/` (warm)** | **`0.470s`** (measured) | Fast; 0 DB queries |
| **2. `POST /accounts/login/` (until `302` redirect)** | **`4.803s`** (measured) | PBKDF2 + 14 SQL queries |
| **3. `GET /` (authenticated homepage after redirect)** | **`2.826s`** (measured; 2nd load: `3.510s`) | 14 SQL queries before local edit |
| **Total (`POST` + 1st `GET /`)** | **`7.629s`** (measured) | Matches prior `7.53s–7.79s` combined redirect measurements |

Live `/system-status` check:
- `database`: `healthy` (`django.db.backends.postgresql`)
- `static_files`: `healthy` (`/app/staticfiles`)
- **`cache`: `degraded`** — Redis remains degraded in Render Environment.

---

## 2. Stage-by-Stage SQL & Execution Profile (Local Profiler)

| Stage | Measured Locally (SQLite) | SQL Queries | Notes |
| :--- | :--- | :--- | :--- |
| **`POST /accounts/login/`** | `477.9 ms` (`PBKDF2`: ~`350 ms`) | **`14` queries** | `axes_accessattempt` SUM, `accounts_user` SELECT, `django_session` SELECT+INSERT, `axes_accessattempt` SELECT + `axes_accesslog` INSERT, `accounts_user.last_login` UPDATE, `django_session` UPDATE |
| **`GET /` (before local edit)** | `66.3 ms` | **`14` queries** | `SiteSettings`, `django_session` SELECT, `accounts_user`, `CustomerAccountSettings`, `Cart` + `CartItem` (2 queries), `Category`, `Product` + `ProductImage`, `django_session` UPDATE (`SESSION_SAVE_EVERY_REQUEST=True`) |
| **`GET /` (after local `cart_context` edit)** | `86.4 ms` (local variance) | **`13` queries** | Replaced 2 `Cart`/`CartItem` queries with 1 `SUM(quantity)` aggregate |

---

## 3. Root Cause Analysis (Measured Facts vs. Hypotheses)

1. **Cross-Region Database Latency (Hypothesis — not directly measured inside Render):**
   - `shopsense-web` is deployed in **Render Oregon (US West)** while **Neon PostgreSQL (`br-jolly-sun-biicgdt7`)** and **Upstash Redis** are in **Singapore (`ap-southeast-1`)**.
   - Hypothesis: each synchronous SQL round-trip across Oregon ↔ Singapore adds ~180–220 ms of network RTT, which across ~23–25 SQL round-trips (`POST /accounts/login/` + `GET /`, including `SESSION_SAVE_EVERY_REQUEST=True` writing `UPDATE django_session` on every `GET`) plus PBKDF2 hashing on Render Free (`0.1` shared vCPU) accounts for most of the measured `7.629s` total.
2. **Redundant `cart_context` Query (Measured locally in `orders/context_processors.py`):**
   - `Cart.objects.filter(user=request.user).first()` followed by `cart.total_items` executed 2 SQL queries on every authenticated page load.
3. **Redis Health (Measured on `/system-status`):**
   - Redis remains **`degraded`** on `/system-status` because `REDIS_URL` in Render Environment needs the Upstash **Password** (`rediss://default:<UPSTASH_PASSWORD>@perfect-lemming-206336.upstash.io:6379`).
   - With `c0c73be` (`SOCKET_CONNECT_TIMEOUT: 2`, `SOCKET_TIMEOUT: 2`, `ssl.CERT_REQUIRED`, `IGNORE_EXCEPTIONS: True`), failed cache lookups fall back safely without crashing login.

---

## 4. Local Optimization Implemented (Not Yet Deployed)

- **[orders/context_processors.py](file:///c:/Users/adich/OneDrive/Desktop/infosys%20project/orders/context_processors.py):** Replaced the 2-query `Cart` + `cart.total_items` lookup with `CartItem.objects.filter(cart__user=request.user).aggregate(total=Sum('quantity'))['total'] or 0` (1 query; `Cart.user` is a `OneToOneField`, so duplicate carts per user cannot exist, and no-cart/empty-cart returns `0`).
- *(Evaluated and reverted `SiteSettings.get_solo()` `LocMemCache` caching in `dashboard/models.py` after cross-test `LocMemCache` persistence caused 5 test failures on transaction rollback.)*
- Preserved: PBKDF2 password hashing, CSRF, `django-axes`, `SESSION_SAVE_EVERY_REQUEST=True`, and all role permissions.

---

## 5. Verification Results (Local)

- **`manage.py check`:** `System check identified no issues (0 silenced).` (**PASS**)
- **`manage.py makemigrations --check --dry-run`:** `No changes detected` (**PASS**)
- **`pytest tests/ --tb=short -q`:** **`373 passed in 26.01s`**, `0 failed`, `0 skipped` (**PASS**)
- **`git diff --check`:** clean (**PASS**)

---

## 6. Remaining Limitations & Recommendations

1. **No Production Improvement Claimed:** Only `1` SQL query was removed locally in `orders/context_processors.py` and it is **not yet deployed**; the live `7.629s` login + homepage duration remains unaddressed in production until region co-location and `REDIS_URL` are resolved.
2. **Infrastructure Region Co-Location (Hypothesis):** Co-locating Render web/API services with Neon and Upstash in the same region would reduce per-query DB RTT.
3. **Upstash `REDIS_URL`:** Update `REDIS_URL` in Render Environment to use the Upstash **Password** so `/system-status` switches from `degraded` to `healthy`.
