# ShopSense – Post-Deployment Performance Verification Report

**Date:** 2026-12-22
**Target:** `https://shopsense-web.onrender.com` & `https://shopsense-api-s6w8.onrender.com`
**Expected Commit:** `e59b0f1`

---

## 1. Live Health Verification (Phase 1)

- **`https://shopsense-web.onrender.com/system-status`:** HTTP `200` (`status: "healthy"`)
  - `database`: `healthy` (`django.db.backends.postgresql`)
  - `static_files`: `healthy` (`/app/staticfiles`)
  - **`cache`: `degraded`** *(Note: Redis is **still reporting `degraded`** on the live `/system-status` endpoint; `REDIS_URL` on `shopsense-web` is still not connecting/authenticating to Upstash.)*
  - `disk_space`: `healthy` (`62,264.7 MB` free)
  - `memory`: `healthy` (`61.8%` used)
- **`https://shopsense-api-s6w8.onrender.com/api/health`:** HTTP `200` (`status: "healthy"`, `database: "connected"`)

---

## 2. Measurement Methodology

- Sequential, single-client HTTPS requests from Python (`urllib.request` + `http.cookiejar` + `NoRedirect`) with no concurrent load.
- Measured **1 initial + 5 warm** `GET /accounts/login/` requests.
- Measured **5 separate** `POST /accounts/login/` requests strictly until `HTTP 302` (`Location=/`), excluding redirect target fetch.
- Measured **1st + 5 subsequent warm** authenticated `GET /` requests using the authenticated session.
- Test account used: `guest.demo@shopsense.demo` (no credentials or session tokens logged).

---

## 3. New Timing Table (All Measured Live)

| Request Type | Run 1 | Run 2 | Run 3 | Run 4 | Run 5 | Min | Median | Max | Avg |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **`GET /accounts/login/` (warm)** | `0.366s` | `0.326s` | `0.335s` | `0.345s` | `0.350s` | **`0.326s`** | **`0.345s`** | **`0.366s`** | **`0.345s`** |
| **`POST /accounts/login/` (until `302`)** | `4.828s` | `4.748s` | `4.321s` | `4.499s` | `4.404s` | **`4.321s`** | **`4.499s`** | **`4.828s`** | **`4.560s`** |
| **`GET /` (authenticated warm)** | `3.065s` | `2.965s` | `2.852s` | `2.916s` | `4.081s` | **`2.852s`** | **`2.965s`** | **`4.081s`** | **`3.176s`** |

- Initial `GET /accounts/login/` (warm container): **`0.501s`** (`HTTP 200`)
- 1st Authenticated `GET /`: **`2.863s`** (`HTTP 200`, `61,536` bytes)

---

## 4. Baseline Comparison

| Metric | Previous Baseline | New Median | % Change |
| :--- | :---: | :---: | :---: |
| **Login `GET /accounts/login/`** | `0.470s` | **`0.345s`** | **`-26.6%`** (faster) |
| **Login `POST /accounts/login/` (to `302`)** | `4.803s` | **`4.499s`** | **`-6.3%`** (minor improvement / variance) |
| **Homepage `GET /` (warm)** | `2.826s` | **`2.965s`** | **`+4.9%`** (unchanged / variance) |
| **Combined (`POST` + `1st GET /`)** | `7.629s` | **`7.363s`** | **`-3.5%`** (unchanged) |

---

## 5. Remaining Bottlenecks & Recommendations

1. **Redis Still `degraded` on `shopsense-web`:**
   - `/system-status` still returns `"cache": {"status": "degraded"}`. Verify `REDIS_URL` in Render **`shopsense-web` → Environment** uses the standard Redis TLS format `rediss://default:<REDIS_PASSWORD>@perfect-lemming-206336.upstash.io:6379` (using the **Password** from Upstash **Details**, not `UPSTASH_REDIS_REST_TOKEN`), and redeploy if needed.
2. **Oregon ↔ Singapore Cross-Region Latency (Primary `POST` + `GET /` Bottleneck):**
   - With `POST` at `~4.50s` and `GET /` at `~2.97s`, the dominant remaining bottleneck is trans-Pacific DB RTT (~180–220 ms/query across ~23–25 synchronous SQL queries) plus Render Free `0.1` shared vCPU.
   - Co-locating Render services in **Singapore** (matching Neon & Upstash `ap-southeast-1`) is recommended for sub-second login + homepage loads.
