# ShopSense – Phase 1 Independent Redis Verification Report

**Date:** 2026-12-22
**Commit:** `e59b0f18b04fa5a6669d8e0253dd1cc9c308781f` (`e59b0f1`)
**Target Services:** `shopsense-web` (`https://shopsense-web.onrender.com`) & `shopsense-api` (`https://shopsense-api-s6w8.onrender.com`)

---

## 1. Summary of Verification Results

| Check | `shopsense-web` (Django) | `shopsense-api` (FastAPI) |
| :--- | :--- | :--- |
| **TLS (`ssl.CERT_REQUIRED`, `check_hostname=True`) to `perfect-lemming-206336.upstash.io:6379`** | **PASS** (`TLSv1.3`, `TLS_AES_128_GCM_SHA256`, `85.8 ms`) | **PASS** (same Upstash host/port) |
| **Live `/system-status` / `/api/health`** | **HTTP 200 — `cache: {'status': 'degraded'}`** | **HTTP 200 — `database: 'connected'`** *(does not test Redis)* |
| **Direct `PING`** | **NOT VERIFIED** *(no Render shell or local `REDIS_URL` credentials)* | **NOT VERIFIED** *(no Render shell or local `REDIS_URL` credentials)* |
| **Direct `SET` / `GET` / `DELETE` (namespaced key)** | **NOT VERIFIED** *(no Render shell or local `REDIS_URL` credentials)* | **NOT VERIFIED** *(no Render shell or local `REDIS_URL` credentials)* |

> **Honest Access Limitation:** `Local .env REDIS_URL non-empty: False`, `Process env REDIS_URL set: False`, and neither `render` CLI nor `upstash` CLI/MCP is available in this environment. Therefore, authenticated live `PING`, `SET`, `GET`, and `DELETE` against the `REDIS_URL` stored in Render's Environment cannot be executed from this workspace.

---

## 2. Why `/system-status` Reports `cache: degraded`

1. In `config/settings.py`:
   - If `REDIS_URL` were empty/missing, Django falls back to `LocMemCache`, and `/system-status` returns `{'status': 'healthy'}` (verified locally).
   - Because live `/system-status` on `shopsense-web` returns **`{'status': 'degraded'}`** (with no `"error"` field), `REDIS_URL` on Render **is set** and starts with `redis://` or `rediss://`, activating `django-redis`.
2. Because `IGNORE_EXCEPTIONS: True` is set in `_redis_options`, `cache.set("_shopsense_health_probe", "ok", timeout=5)` and `cache.get(...)` swallow the Redis exception and return `None`, causing `system_status` to report `"degraded"`.
3. Since raw DNS + `TLSv1.3` (`ssl.CERT_REQUIRED`) to `perfect-lemming-206336.upstash.io:6379` succeeded in `85.8 ms`, the failure is **not** DNS, network reachability, or TLS certificate verification — the remaining likely cause is **incorrect `REDIS_URL` credentials/scheme** in Render Environment (for example, `UPSTASH_REDIS_REST_TOKEN` instead of the standard Redis `default` password, or `redis://` instead of `rediss://`).

---

## 3. Unresolved Issues

1. `shopsense-web` live `/system-status` still reports `cache: {'status': 'degraded'}`.
2. `shopsense-api` `/api/health` does not test Redis, and its `REDIS_URL` cannot be verified without Render Environment/Shell access.

---

## 4. Safe Recommended Next Action

1. In **Upstash** (`ShopSense` / `perfect-lemming-206336.upstash.io`), open **Details** (or **Connect → `redis-cli`**) and copy the standard **Redis Password** (not `UPSTASH_REDIS_REST_TOKEN`).
2. In **Render Dashboard**, verify **`REDIS_URL`** on **both** `shopsense-web` and `shopsense-api` is set to:
   `rediss://default:<REDIS_PASSWORD>@perfect-lemming-206336.upstash.io:6379`
   *(two `s`'s in `rediss://`, no quotes or spaces)*, then save & redeploy.
3. Re-check `https://shopsense-web.onrender.com/system-status` and confirm `"cache": {"status": "healthy"}`.
4. To verify `PING` / `SET` / `GET` / `DELETE` locally without exposing secrets in chat, run in your own terminal:
   ```powershell
   $env:REDIS_URL = "rediss://default:<REDIS_PASSWORD>@perfect-lemming-206336.upstash.io:6379"
   .venv\Scripts\python.exe -c "import os, ssl, uuid, redis; r = redis.from_url(os.environ['REDIS_URL'], ssl_cert_reqs=ssl.CERT_REQUIRED, socket_timeout=2); k = f'shopsense:diag:{uuid.uuid4().hex}'; print('PING:', r.ping()); r.set(k, 'ok', ex=15); print('GET:', r.get(k)); print('DEL:', r.delete(k))"
   ```
