# ShopSense – Final Staging Deployment Report

**Date:** 2026-12-22  
**Repository:** `Adichowdary/ShopSense` (`main`)  
**Verified Deployed Commit:** `0f3609b7dc80fb0aa691a8c710b063ce1b23044b` (`0f3609b`)  
**Hosting:** Render Blueprint `exs-dc6qgl7f3r2c73cnu48g` (Free plan, Docker runtime)  
**Database:** Neon PostgreSQL staging branch `br-jolly-sun-biicgdt7` (`neondb`, pooled SSL endpoint)  

---

## 1. Live Services Deployed

| Service | Render Service ID | Public URL | Plan | Status |
| :--- | :--- | :--- | :--- | :--- |
| `shopsense-web` | `srv-dcl92hl9el5s73dvv0jg` | `https://shopsense-web.onrender.com` | Free (Docker) | **PASS (Live)** |
| `shopsense-api` | `srv-dcl92hl9el5s73dvv0j0` | `https://shopsense-api-s6w8.onrender.com` | Free (Docker) | **PASS (Live)** |

---

## 2. Live Verification Results

### A. `shopsense-web` (`https://shopsense-web.onrender.com`) — **ALL 18 CHECKS PASS**
- **Public Storefront:**
  - `GET /` → **HTTP 200** (`PASS`)
  - `GET /products/` → **HTTP 200** (`PASS`)
  - `GET /orders/cart/` (unauthenticated) → redirects to `/accounts/login/?next=/orders/cart/` (**HTTP 200**, `PASS`)
  - `GET /system-status` → **HTTP 200** (`database: healthy`, `static_files: healthy`, `cache: degraded` via safe fallback, `PASS`)
  - `GET /static/images/favicon.svg` → **HTTP 200** (`PASS`)
  - `GET /accounts/login/` → **HTTP 200**, `Set-Cookie: csrftoken` present (`PASS`)
- **Customer Portal (`guest.demo@shopsense.demo`):**
  - `GET /` → **HTTP 200** (`PASS`)
  - `GET /orders/cart/` → **HTTP 200** (`PASS`)
  - `GET /orders/my-orders/` → **HTTP 200** (`PASS`)
  - `GET /accounts/settings/` → **HTTP 200** (`PASS`)
  - `GET /orders/checkout/` (empty cart) → safely redirects to `/orders/cart/` (**HTTP 200**, `PASS`)
- **Vendor Portal & Isolation (`demo.vendor.spices@shopsense.demo`):**
  - `GET /vendors/dashboard/` → **HTTP 200** (`PASS`)
  - `GET /vendors/products/` → **HTTP 200** (`PASS`)
  - `GET /vendors/orders/` → **HTTP 200** (`PASS`)
  - `GET /dashboard/` (Admin URL as Vendor) → blocked/redirected to `/vendors/dashboard/` (`PASS`)
- **Admin Portal (`admin@shopsense.com`):**
  - `GET /dashboard/` → **HTTP 200** (`PASS`)
  - `GET /dashboard/vendors/` → **HTTP 200** (`PASS`)
  - `GET /dashboard/products/` → **HTTP 200** (`PASS`)
  - `GET /dashboard/categories/` → **HTTP 200** (`PASS`)
  - `GET /dashboard/orders/` → **HTTP 200** (`PASS`)
  - `GET /dashboard/settings/` → **HTTP 200** (`PASS` after applying `dashboard` `0001` & `0002` migrations on Neon `staging`)
  - `GET /dashboard/bi/` → **HTTP 200** (`PASS`)
- **Security Headers on `/` (`PASS`):**
  - `Strict-Transport-Security: max-age=31536000; includeSubDomains; preload`
  - `Content-Security-Policy`: active
  - `X-Frame-Options: DENY`
  - `X-Content-Type-Options: nosniff`
  - `Referrer-Policy: same-origin`

### B. `shopsense-api` (`https://shopsense-api-s6w8.onrender.com`)
- `GET /api/health` → **HTTP 200**, `X-Process-Time-Ms: 175.70` (`PASS`)
  - Body: `{"status":"healthy","service":"ShopSense FastAPI Analytics Engine","version":"3.0.0","checks":{"database":"connected"}}`
- `GET /docs` → **HTTP 200**, `X-Process-Time-Ms: 0.60` (`PASS`)

---

## 3. Automated Regression & Pre-Deploy Checks

- `manage.py check`: `System check identified no issues (0 silenced).` (`PASS`)
- `manage.py makemigrations --check --dry-run`: `No changes detected` (`PASS`)
- `pytest tests/ --tb=short -q` (after `requirements.txt` fix): **373 passed in 17.99s**, `0 failed`, `0 skipped` (`PASS`)
- `pytest tests/test_fastapi_analytics.py --tb=short -q` (after `api/start.py` & `AXES_LOCKOUT_TEMPLATE` fixes): **27 passed in 3.66s** (`PASS`)

---

## 4. Deployment Fixes Applied

1. **`2d9ed81`** — Added missing runtime dependencies (`numpy`, `scikit-learn`, `openpyxl`, `reportlab`, `psutil`) to `requirements.txt`.
2. **`1e3a3d9`** — Added `api/start.py` and updated `render.yaml` `dockerCommand` to `python -m api.start` so Uvicorn binds cleanly to Render's `$PORT` without shell quoting issues.
3. **`0f3609b`** — Added default `'accounts/lockout.html'` for `AXES_LOCKOUT_TEMPLATE` in `config/settings.py` and added `AXES_LOCKOUT_TEMPLATE` to `shopsense-api` in `render.yaml`.

---

## 5. Remaining Post-Deploy Configuration Items

1. **Update `FASTAPI_PUBLIC_URL` on `shopsense-web`:** Set to `https://shopsense-api-s6w8.onrender.com` (matching the `-s6w8` suffix assigned by Render) so CSP `connect-src` matches the live API origin.
2. **Upstash Redis (`cache: degraded`):** Verify `REDIS_URL` (`rediss://default:<password>@perfect-lemming-206336.upstash.io:6379`) in Render Environment if live Redis caching is needed; fallback cache is active and healthy.
3. **Demo Login Accounts on Neon Staging:** Register a customer at `/accounts/register/` or seed/update demo user passwords (`admin@shopsense.com`, `demo.vendor.spices@shopsense.demo`, `guest.demo@shopsense.demo`) on Neon branch `br-jolly-sun-biicgdt7` if one-click Demo Login is needed on staging.
4. **Credential Hygiene:** Rotate any secrets that were previously pasted in chat (Neon staging password, Cloudinary API secret, Upstash token) in their respective provider dashboards.
