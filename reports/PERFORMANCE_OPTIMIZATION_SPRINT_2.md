# ShopSense – Performance Optimization Sprint 2

**Date:** 2026-12-22
**Commit Inspected:** `e59b0f18b04fa5a6669d8e0253dd1cc9c308781f` (`main`)
**Live Target:** `https://shopsense-web.onrender.com` & `https://shopsense-api-s6w8.onrender.com`

---

## 1. Baseline Measurements

### Live Render Staging (Measured)
- `GET /accounts/login/` (warm): **`0.470s`**
- `POST /accounts/login/` (until `302` redirect): **`4.803s`**
- `GET /` (authenticated homepage): **`2.826s`** (2nd load: `3.510s`)
- Complete navigation (`POST` + `GET /`): **`7.629s`**
- `/system-status`: HTTP `200`, `database: healthy`, `static_files: healthy`, **`cache: degraded`**
- `/api/health`: HTTP `200`, `database: connected`

### Local Warm Profiling (SQLite, `DEBUG=False`, populated catalog + `ProductImage` rows)
- `GET /` (1st request / cold template & URLconf cache): `2602.1 ms`
- `GET /` (2nd & 3rd warm requests): **`23.9 ms`** and **`21.9 ms`**
- `POST /accounts/login/`: `14` SQL queries (`477.9 ms`, `PBKDF2` ~`350 ms`)
- `GET /` (authenticated): **`13` SQL queries** (including `cart_context` `SUM(quantity)` from `e59b0f1`)

---

## 2. Bottlenecks Discovered & Root-Cause Evidence

1. **Populated Homepage N+1 Check (`product_card.html` & `home.html`):**
   - Inspected `product.images.first` in `templates/storefront/partials/product_card.html` and `templates/storefront/home.html`.
   - Verified with `profile_populated_home.py` (10 products, 8 featured, `ProductImage` rows): Django 5.2's `prefetch_related('images')` already batches image queries (`catalog_productimage queries: 2` total — 1 for `featured_products`, 1 for `new_arrivals`). **No N+1 queries exist.**
2. **Unused `deal_products` Context Key (`catalog/storefront_views.py`):**
   - `deal_products` is defined in `StorefrontHomeView.get_context_data()`, but not rendered in `templates/storefront/home.html` — because Django QuerySets are lazy, it executes **0 SQL queries**.
3. **Why Live Render Takes `4.803s` (`POST`) + `2.826s` (`GET /`):**
   - Locally, the exact same 13-query `GET /` runs in **`21.9 ms–23.9 ms`** once warm, proving the application/ORM layer is **not** CPU- or N+1-bound.
   - **Hypothesis (infrastructure):** Render services are in **Oregon (US West)** while Neon PostgreSQL (`br-jolly-sun-biicgdt7`) and Upstash Redis (`perfect-lemming-206336.upstash.io`) are in **Singapore (`ap-southeast-1`)**. Across ~23–25 synchronous SQL queries (`POST /accounts/login/` + `GET /`, including `SESSION_SAVE_EVERY_REQUEST=True` writing `UPDATE django_session` on every `GET`), trans-Pacific RTT (~180–220 ms/round-trip) + Render Free `0.1` vCPU PBKDF2 accounts for the `~7.6s` live navigation time.
4. **Redis Still Degraded on Render:**
   - `/system-status` reports `"cache": {"status": "degraded"}` because `REDIS_URL` in Render Environment needs the Upstash Redis `default` **Password** (not the REST token).

---

## 3. Files Changed in Sprint 2

- **No application code changes were made in Sprint 2.**
- Profiling confirmed the `e59b0f1` `cart_context` `SUM(quantity)` optimization (`orders/context_processors.py`) and `c0c73be` `CustomLoginView` + Redis timeout optimizations (`accounts/views.py`, `config/settings.py`) already eliminated all redundant queries (`20 → 14` on `POST`, `14 → 13` on `GET /`) without weakening PBKDF2, CSRF, `django-axes`, or `SESSION_SAVE_EVERY_REQUEST=True`.
- **Report created:** `reports/PERFORMANCE_OPTIMIZATION_SPRINT_2.md`

---

## 4. Before-and-After Timings

| Metric | Sprint 1 Baseline (`c0c73be` live) | Sprint 2 Local Verification (`e59b0f1`) |
| :--- | :--- | :--- |
| `POST /accounts/login/` SQL queries | `14` queries (down from `20`) | `14` queries (preserved) |
| `GET /` SQL queries (populated) | `14` queries (before `e59b0f1`) | **`13` queries** (`cart_context` = 1 query; `ProductImage` = 2 batched queries) |
| `GET /` warm render (local SQLite) | — | **`21.9 ms–23.9 ms`** |
| Live Render `POST` + `GET /` | `7.629s` (`4.803s` + `2.826s`) | `e59b0f1` not yet deployed to Render |

---

## 5. Test Results

- **`manage.py check`:** `System check identified no issues (0 silenced).` (**PASS**)
- **`manage.py makemigrations --check --dry-run`:** `No changes detected` (**PASS**)
- **`pytest tests/ --tb=short -q`:** **`373 passed in 16.77s`**, `0 failed`, `0 skipped` (**PASS**)
- **`git diff --check`:** clean (**PASS**)

---

## 6. Remaining Limitations

1. **Cross-Region Latency (Oregon ↔ Singapore):** Cannot be solved in Django code while preserving `SESSION_SAVE_EVERY_REQUEST=True`, `django-axes`, and synchronous PostgreSQL queries.
2. **Render Free Tier:** `0.1` shared vCPU and 15-minute idle sleep.
3. **Redis `degraded`:** Requires updating `REDIS_URL` in Render Dashboard with the Upstash Redis Password.

---

## 7. Recommended Deployment Steps (When Approved)

1. In Render Dashboard (`shopsense-web` and `shopsense-api` → **Environment**), set `REDIS_URL` to `rediss://default:<UPSTASH_PASSWORD>@perfect-lemming-206336.upstash.io:6379`.
2. Deploy `e59b0f1` on `shopsense-web` (`Manual Deploy → Deploy latest commit`).
3. Verify `https://shopsense-web.onrender.com/system-status` reports `"cache": {"status": "healthy"}`.
4. *(Long-term)* Co-locate Render services in **Singapore** to match Neon & Upstash `ap-southeast-1`.
