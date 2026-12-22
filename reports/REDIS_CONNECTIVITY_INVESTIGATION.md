# ShopSense – Redis Connectivity Root Cause Investigation

**Date:** 2026-12-22
**Commit Inspected:** `e59b0f18b04fa5a6669d8e0253dd1cc9c308781f`
**Target Endpoint:** `https://shopsense-web.onrender.com/system-status`
**Installed Packages:** `django-redis==7.0.0`, `redis==8.2.0`

---

## 1. Executive Summary & Root Cause

Live `/system-status` on `shopsense-web` returns HTTP `200` with:
```json
"cache": {"status": "degraded"}
```

**Root Cause:** `REDIS_URL` on Render (`shopsense-web`) **is set** and starts with `redis://` or `rediss://`, so `django-redis` is active, **but the Redis command (`set`/`get`) fails at runtime** (most likely due to an **incorrect Upstash Redis password** — e.g., using the Upstash REST API token instead of the standard Redis `default` password — or using `redis://` without TLS against Upstash's TLS endpoint). Because `IGNORE_EXCEPTIONS: True` is enabled in `config/settings.py`, `django-redis` swallows the exception and returns `None`, causing `system_status` to report `"degraded"` with no `"error"` field.

---

## 2. Diagnostic Elimination Table

| Potential Cause | Status | Evidence |
| :--- | :--- | :--- |
| **Missing `REDIS_URL` (empty string)** | **Eliminated** | When `REDIS_URL=''`, `config/settings.py` uses `LocMemCache`, and `system_status` returns `{'status': 'healthy'}` (verified locally). |
| **TLS Certificate Verification (`ssl.CERT_REQUIRED`)** | **Eliminated** | A live TLS 1.3 handshake (`ssl.create_default_context()`, full cert & hostname verification) to `perfect-lemming-206336.upstash.io:6379` succeeded in `267.4 ms` (`TLS_AES_128_GCM_SHA256`). |
| **DNS / Network Connectivity** | **Eliminated** | `perfect-lemming-206336.upstash.io` resolved cleanly to `13.200.201.38` and accepted TCP+TLS on port `6379`. |
| **Connection Timeout (`2s`)** | **Eliminated** | TLS handshake + connect takes ~`267 ms` locally; `2s` `SOCKET_CONNECT_TIMEOUT` / `SOCKET_TIMEOUT` (`c0c73be`) is sufficient and prevents long hangs. |
| **Health-Check Logic (`config/views.py`)** | **Working as Designed** | `system_status` sets `"ok"` for 5s and reads it back; with `IGNORE_EXCEPTIONS=True`, a failed Redis `set`/`get` returns `None`, producing `{"status": "degraded"}` without crashing `/system-status`. |
| **Incorrect `REDIS_URL` Credentials / Scheme on Render** | **Likely Root Cause** | Testing `rediss://default:<wrong_pw>@perfect-lemming-206336.upstash.io:6379` locally reproduces the exact live output: HTTP `200`, `{'status': 'degraded'}`. Earlier in setup, Upstash REST credentials (`UPSTASH_REDIS_REST_URL` / `UPSTASH_REDIS_REST_TOKEN`) were seen instead of the standard Redis `rediss://` URL. |

---

## 3. Configuration & Code Inspection

- **`config/settings.py` (lines 266–292):**
  - Activates `django_redis.cache.RedisCache` only when `REDIS_URL.startswith(('redis://', 'rediss://'))`.
  - Sets `IGNORE_EXCEPTIONS: True`, `SOCKET_CONNECT_TIMEOUT: 2`, `SOCKET_TIMEOUT: 2`, `retry_on_timeout: False`, `health_check_interval: 30`, and `ssl_cert_reqs: ssl.CERT_REQUIRED` for `rediss://`.
  - Falls back to `LocMemCache` when `REDIS_URL` is empty or does not start with `redis://`/`rediss://`.
- **`render.yaml`:**
  - Both `shopsense-web` and `shopsense-api` define `REDIS_URL` with `sync: false` (manually entered in Render Dashboard).
- **`config/views.py` (`system_status`, lines 99–106):**
  - Probes `cache.set("_shopsense_health_probe", "ok", timeout=5)` and `cache.get(...)`, marking `"healthy"` if `"ok"` and `"degraded"` otherwise.

---

## 4. Local Fallback Verification

- **Unreachable `rediss://` (`127.0.0.1:6399`):** `system_status` returned HTTP `200` with `{'status': 'degraded'}` (no unhandled exception).
- **Invalid password against `perfect-lemming-206336.upstash.io:6379`:** `system_status` returned HTTP `200` with `{'status': 'degraded'}` (no unhandled exception).
- **Empty `REDIS_URL` (`LocMemCache`):** `system_status` returned HTTP `200` with `{'status': 'healthy'}`.

---

## 5. Exact Instructions to Fix & Verify in Upstash + Render

1. **Get the Standard Redis TLS URL from Upstash (not REST API):**
   - Open your Upstash **`ShopSense`** database (`perfect-lemming-206336.upstash.io`).
   - Scroll above **REST API** to **Connect** → **`redis-cli`** (or **Details** → **Password**).
   - Copy the **`rediss://`** connection string (must start with **`rediss://`**, two `s`'s, format: `rediss://default:<REDIS_PASSWORD>@perfect-lemming-206336.upstash.io:6379`).
   - Do **not** use `UPSTASH_REDIS_REST_URL` (`https://...`) or `UPSTASH_REDIS_REST_TOKEN`.
2. **Update Render Environment:**
   - Open **`shopsense-web` → Environment** (`https://dashboard.render.com/web/srv-dcl92hl9el5s73dvv0jg/env`).
   - Edit **`REDIS_URL`**, paste the exact `rediss://default:<REDIS_PASSWORD>@perfect-lemming-206336.upstash.io:6379` string (no quotes or spaces), and click **Save, rebuild, and deploy**.
   - Repeat for **`shopsense-api` → Environment** (`REDIS_URL`).
3. **Verify Live:**
   - After `shopsense-web` finishes redeploying, open `https://shopsense-web.onrender.com/system-status`.
   - Confirm `"cache": {"status": "healthy"}`.
