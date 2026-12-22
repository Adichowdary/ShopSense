# ShopSense – Sprint 1: FastAPI Authentication Security Report

**Date:** 2026-12-22
**Scope:** Improvement 1 from `reports/SHOPSENSE_NEXT_LEVEL_IMPROVEMENT_ROADMAP.md`
**Status:** Implemented & verified locally (not committed, pushed, or deployed)

---

## 1. Root Cause

In `api/main.py`, `POST /api/v1/auth/token` and `POST /api/auth/token` (`issue_token`) called:
```python
user = authenticate(username=credentials.email, password=credentials.password)
```
without passing a Django `HttpRequest` (`request=`). Because `config/settings.py` configures `axes.backends.AxesStandaloneBackend` as the first backend in `AUTHENTICATION_BACKENDS`, `AxesStandaloneBackend.authenticate()` raises `AxesBackendRequestParameterRequired` in production (`AXES_ENABLED=True`). Additionally, FastAPI token issuance bypassed Django's `AxesMiddleware` and had no brute-force rate limiting.

---

## 2. Files Changed

1. **`api/security.py`** *(new)*
   - `extract_client_ip(request)`: Trusted-proxy-aware client IP extraction using `AXES_IPWARE_PROXY_COUNT` (peeling from the right of `X-Forwarded-For` only when the direct TCP peer is a trusted private/loopback proxy, validating with `ipaddress.ip_address()`, and ignoring spoofed left-most `X-Forwarded-For` entries).
   - `build_django_auth_request(request, client_ip)`: Builds a minimal `django.http.HttpRequest` with `REMOTE_ADDR`, `HTTP_USER_AGENT`, `HTTP_ACCEPT`, `SERVER_NAME`, and `SERVER_PORT` for `AxesStandaloneBackend`.
   - `check_rate_limit(client_ip)`, `record_auth_failure(client_ip)`, `clear_auth_failures(client_ip)`: Shared Django cache (`django-redis` when healthy) sliding-window rate limiter (`5` failed attempts / `60s` → HTTP `429` with `Retry-After`), with a thread-safe in-process `deque` fallback when Redis is unavailable.
2. **`api/main.py`**
   - Updated `issue_token(request: Request, credentials: TokenRequest)` to validate non-empty credentials (`400`), enforce rate limiting (`429` + `Retry-After`), pass `request=django_req` to `authenticate()`, record failures uniformly (`401` `"Invalid email or password."` without user enumeration), and clear failure counters on success.
3. **`tests/test_fastapi_auth_security.py`** *(new)*
   - Added 10 comprehensive tests covering valid tokens, uniform `401` on wrong password/missing user, empty/missing fields (`400`/`422`), inactive user rejection, `AXES_ENABLED=True` compatibility, anti-XFF-spoofing IP extraction, 5-failure → `429` enforcement, window expiry, Redis-unavailable fallback, role-based access (`403`), and token tampering/expiry.

---

## 3. Verification Results

- **`manage.py check`:** `System check identified no issues (0 silenced).` (**PASS**)
- **`manage.py makemigrations --check --dry-run`:** `No changes detected` (**PASS**)
- **`pytest tests/test_fastapi_auth_security.py tests/test_fastapi_analytics.py --tb=short -q`:** **`37 passed in 4.10s`** (**PASS**)
- **`pytest tests/ --tb=short -q`:** **`383 passed in 17.43s`**, `0 failed`, `0 skipped` (**PASS**)
- **`git diff --check`:** clean (**PASS**)

---

## 4. Security Considerations & Remaining Limitations

- **Preserved Protections:** PBKDF2 password hashing, `django-axes`, HMAC-SHA256 Bearer token signing, role/permission checks, and uniform `401` responses (no email enumeration, no credentials logged).
- **Remaining Limitation:** When `REDIS_URL` is degraded in a multi-worker deployment, the in-process fallback protects each worker independently; restoring healthy Upstash `REDIS_URL` in Render enables cross-worker shared rate limiting automatically.
