# ShopSense – Production Redis Discrepancy and Login Bottleneck Investigation

**Date:** 2026-12-22
**Target:** `https://shopsense-web.onrender.com` & `https://shopsense-api-s6w8.onrender.com`
**Live Commit:** `e59b0f1`

---

## 1. Why Redis Health Reports Differed (`shopsense-web` vs. `shopsense-api`)

| Endpoint | What It Actually Checks | Observed Response | Why It Misleads |
| :--- | :--- | :--- | :--- |
| **`shopsense-api` `/api/health`** | Runs `SELECT 1` against PostgreSQL only (`api/main.py`). **Does not check Redis.** | `200 {"status":"healthy",...,"checks":{"database":"connected"}}` | Never tests Redis. |
| **`shopsense-web` `/system-status`** | Probes DB (`SELECT 1`), Cache (`set`/`get`), Static, Disk, Memory (`config/views.py`). | `200 {"status":"healthy",...,"checks":{"cache":{"status":"degraded"}}}` | Top-level `"status"` stays `"healthy"` (`overall_healthy` only turns `False` for `database` or `static_files`), even when `checks.cache.status == "degraded"`. |
| **Localhost (`REDIS_URL=''`)** | Uses `LocMemCache` fallback (`config/settings.py`). | `200 ... "checks":{"cache":{"status":"healthy"}}` | Local `LocMemCache` passes `set`/`get`, whereas live `shopsense-web` has `REDIS_URL` set to `redis://` or `rediss://` and fails silently under `IGNORE_EXCEPTIONS=True`. |

**Verified Connection Tests (No Secrets Exposed):**
- DNS + TLSv1.3 (`ssl.CERT_REQUIRED`, full cert & hostname check) to `perfect-lemming-206336.upstash.io:6379` (`13.200.201.38`): **SUCCEEDED in `267.4 ms`** (`TLS_AES_128_GCM_SHA256`).
- Testing `rediss://default:<wrong_pw>@perfect-lemming-206336.upstash.io:6379` locally with `IGNORE_EXCEPTIONS=True` reproduces the exact live output: HTTP `200`, `{'status': 'degraded'}`.
- **Conclusion:** On live `shopsense-web`, `REDIS_URL` is configured with `redis://`/`rediss://` but fails authentication/protocol at runtime (likely REST token instead of standard Redis `default` password, or non-TLS `redis://`).

---

## 2. Login POST & Homepage Profiling Against Live Neon Staging (`br-jolly-sun-biicgdt7`)

Measured directly against **Neon `staging` (`ap-southeast-1`, Singapore)** from an external client with `53.0 ms` reused DB RTT (and compared against live Render Oregon):

| Operation / Stage | Measured vs. Neon (`53 ms` RTT) | SQL Queries | Live Render (`Oregon`) Median |
| :--- | :---: | :---: | :---: |
| **DB Connect + `SELECT 1`** | `487.7 ms` (1st) / `53.0 ms` (reused) | `1` | — |
| **User Lookup (`accounts_user`)** | `52.9 ms` | `1` | — |
| **PBKDF2 `check_password()`** | `341.5 ms` | `0` | — |
| **`POST /accounts/login/` (total)** | **`1,008.5 ms`** (`sum_sql=638.0 ms`, `non_sql=370.5 ms`) | **`14`** | **`4.499s`** |
| **`GET /` (1st authenticated)** | **`1,066.2 ms`** (`sum_sql=1,032.0 ms`, **`python_render=34.2 ms`**) | **`13`** | `2.863s` |
| **`GET /` (2nd authenticated)** | **`1,404.9 ms`** (`sum_sql=1,378.0 ms`, **`python_render=26.9 ms`**) | **`13`** | **`2.965s`** |
| **`GET /accounts/login/` (0 DB queries)** | — | `0` | **`0.345s`** |

### Key Finding: Server-Side Rendering vs. Network/DB Round-Trips
- **Python/Template Rendering (`GET /`):** Only **`26.9 ms–34.2 ms`** (`< 3%` of total time).
- **External Client ↔ Render Network RTT:** `GET /accounts/login/` (0 DB queries) takes **`0.345s` median**.
- **Database Round-Trip Dominance:** `97%` of `GET /` server time (`1,032 ms–1,378 ms` at `53 ms` RTT; ~`2.6s` at Render Oregon's ~`200 ms` RTT to Singapore) is synchronous PostgreSQL round-trips across `13` queries (including `SESSION_SAVE_EVERY_REQUEST=True` writing `UPDATE django_session` on every `GET`).

---

## 3. Region Comparison & Co-Location Estimate

| Component | Current Region |
| :--- | :--- |
| **Render (`shopsense-web`, `shopsense-api`)** | **Oregon (US West)** |
| **Neon PostgreSQL (`red-grass-70855910`)** | **Singapore (`aws-ap-southeast-1`)** |
| **Upstash Redis (`perfect-lemming-206336`)** | **Singapore (`ap-southeast-1`)** |

**Estimated Impact of Co-Location (Render Singapore ↔ Neon/Upstash Singapore, ~1–5 ms DB RTT instead of ~180–220 ms):**
- `GET /` (`13` queries): DB wait drops from ~`2.6s` → `< 0.1s`; total `GET /` drops from **`2.965s` → ~`0.4s–0.5s`**.
- `POST /accounts/login/` (`14` queries + PBKDF2): DB wait drops from ~`2.8s–3.2s` → `< 0.1s`; total `POST` drops from **`4.499s` → ~`1.0s–1.5s`**.

---

## 4. Safe Recommended Actions (No Changes Applied Yet)

1. **Fix `REDIS_URL` in Render Dashboard** (`shopsense-web` & `shopsense-api` → **Environment**):
   - Use the **standard Redis TLS URL** from Upstash **Details / Connect → `redis-cli`** (`rediss://default:<REDIS_PASSWORD>@perfect-lemming-206336.upstash.io:6379`), not `UPSTASH_REDIS_REST_TOKEN`.
   - Verify `https://shopsense-web.onrender.com/system-status` reports `"cache": {"status": "healthy"}`.
2. **Co-Locate Services in the Same Region (Singapore):**
   - Recreate `shopsense-web` and `shopsense-api` in Render's **Singapore** region to match Neon & Upstash `ap-southeast-1` (Render does not support changing region in-place).
3. **Optional Future Code Note:**
   - Keep PBKDF2, `django-axes`, CSRF, and `SESSION_SAVE_EVERY_REQUEST=True` intact; only revisit `SESSION_SAVE_EVERY_REQUEST` if you explicitly decide to trade strict sliding 1-hour idle expiry for fewer session writes on `GET` requests.
