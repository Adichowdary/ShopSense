# ShopSense – Login Performance Optimization Report

**Date:** 2026-12-22
**Target:** `https://shopsense-web.onrender.com/accounts/login/`
**Scope:** Django login flow, Redis cache configuration, session/axes behavior, and cross-region latency analysis

---

## 1. Executive Summary & Root Causes

Live measurements on Render (`shopsense-web`) showed:
- **Cold `GET /accounts/login/`:** `13.09s` (Render Free tier waking from idle sleep)
- **Warm `GET /accounts/login/`:** `0.46s`
- **`POST /accounts/login/` + redirect to `/`:** `9.21s`
- **`/system-status` cache check:** `"cache": {"status": "degraded"}`

Profiling the codebase and live deployment identified **three contributing factors**:

1. **Duplicate `login()` & Unconditional DB Write in `CustomLoginView.form_valid()` (`accounts/views.py`):**
   - `CustomLoginView.form_valid()` called `login(self.request, user)` **and then** `return super().form_valid(form)`, which invokes Django's `LoginView.form_valid()` and calls `auth_login()` a **second time**.
   - Every successful login executed **20 SQL queries**, including duplicate `axes_accessattempt` lookups, duplicate `axes_accesslog` inserts, duplicate `accounts_user.last_login` updates, plus an unconditional `failed_login_attempts=0` update even when `failed_login_attempts == 0`.
2. **Redis Degraded Without Socket/Connect Timeouts (`config/settings.py`):**
   - `_redis_options` used `IGNORE_EXCEPTIONS: True` without `SOCKET_CONNECT_TIMEOUT`, `SOCKET_TIMEOUT`, or `retry_on_timeout: False`.
   - When `REDIS_URL` is misconfigured or unreachable, cache calls stall until TCP timeout before falling back.
3. **Cross-Region Infrastructure Latency & Free-Tier Compute:**
   - Render services (`shopsense-web`, `shopsense-api`) are deployed in **Oregon (US West)**, whereas Neon PostgreSQL and Upstash Redis (`perfect-lemming-206336.upstash.io`) are in **Singapore (`ap-southeast-1`)**.
   - Each synchronous SQL round-trip across the Pacific adds ~180–220 ms, amplifying the cost of 20 login queries + 14 homepage queries on Render Free (`0.1` shared vCPU).

---

## 2. Files Modified

1. **`accounts/views.py` (`CustomLoginView.form_valid`)**
   - Removed the redundant `login(self.request, user)` call (letting `super().form_valid(form)` perform the single `auth_login()`).
   - Guarded `user.reset_failed_login()` so it only writes to the database when `user.failed_login_attempts` is non-zero or `user.locked_until is not None`.
   - Preserved PBKDF2 password hashing, CSRF, `django-axes` brute-force protection, session rotation, logging, and welcome message.
2. **`config/settings.py` (`CACHES` / `_redis_options`)**
   - Added `SOCKET_CONNECT_TIMEOUT: 2`, `SOCKET_TIMEOUT: 2`, and `CONNECTION_POOL_KWARGS: {'retry_on_timeout': False, 'health_check_interval': 30}` (enforcing `ssl.CERT_REQUIRED` TLS certificate verification for `rediss://` and preserving `IGNORE_EXCEPTIONS: True`).

---

## 3. Profiling & Before/After Measurements

### A. Live Render Staging Measurements (Before Code Changes, Oregon → Singapore)
- 1st `GET /accounts/login/` (cold wake-up): **`13.09s`**
- 2nd `GET /accounts/login/` (warm): **`0.46s`**
- `POST /accounts/login/` + redirect to `/`: **`9.21s`**
- `/system-status` cache status: **`degraded`**

### B. Local Login Stage Profiling (SQLite + `LocMemCache`, PBKDF2 preserved)

| Metric | Before | After | Change |
| :--- | :--- | :--- | :--- |
| `PBKDF2 authenticate()` | `342.3 ms` | `358.5 ms` | Preserved (security unchanged) |
| `POST /accounts/login/` SQL queries | **`20` queries** | **`14` queries** | **-6 queries (-30%)** |
| Duplicate `axes_accesslog` / `last_login` writes | 2× per login | 1× per login | Eliminated |
| Unnecessary `failed_login_attempts` reset write | Always | Only when non-zero / locked | Eliminated on clean logins |
| `GET /` (authenticated homepage) SQL queries | `14` queries | `14` queries | Unchanged |

*(Note: Live Render POST timing after these edits is not yet measured because deployment/push requires explicit user approval.)*

---

## 4. Verification & Test Results

- `manage.py check`: `System check identified no issues (0 silenced).` (**PASS**)
- `manage.py makemigrations --check --dry-run`: `No changes detected` (**PASS**)
- `pytest tests/ --tb=short -q`: **373 passed in 27.11s**, `0 failed`, `0 skipped` (**PASS**)
- `git diff --check`: clean (**PASS**)
- Unreachable Redis fallback test (`rediss://default:bad@127.0.0.1:6399` with `IGNORE_EXCEPTIONS=True`): returned `None` safely without raising an exception (**PASS**).

---

## 5. Manual Dashboard Instructions for `REDIS_URL` (Render)

To switch `/system-status` cache from `degraded` to `healthy`:

1. Open your Upstash **`ShopSense`** database (`perfect-lemming-206336.upstash.io`) → **Details** card → copy the **Password** *(not the REST API token)*.
2. Open **`shopsense-web` → Environment** on Render (`https://dashboard.render.com/web/srv-dcl92hl9el5s73dvv0jg/env`).
3. Edit **`REDIS_URL`** and set it to:
   `rediss://default:<UPSTASH_PASSWORD>@perfect-lemming-206336.upstash.io:6379`
4. Repeat for **`shopsense-api` → Environment** (`REDIS_URL`).
5. Save changes so Render redeploys.

---

## 6. Remaining Infrastructure Limitations

1. **Oregon ↔ Singapore Cross-Region Latency:** Moving Render services to **Singapore** (or Neon/Upstash to **Oregon**) would eliminate ~180–220 ms per DB/Redis round-trip. Render does not allow changing an existing service's region in-place; it requires recreating services in the Singapore region if desired later.
2. **Render Free-Tier Spin-Down:** Free web services sleep after 15 minutes of inactivity (~13–50s wake-up on the first cold request).
