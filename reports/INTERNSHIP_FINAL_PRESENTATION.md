# ShopSense – Infosys Internship Final Presentation

## 1. Problem Statement
Growing multi-vendor marketplaces need more than a storefront: they require **race-condition-safe inventory**, **strict multi-tenant vendor isolation**, **real-time executive BI**, and **actionable demand/customer intelligence** without sacrificing security or maintainability.

## 2. Project Objectives
- Deliver an end-to-end multi-vendor e-commerce platform (**Customer**, **Vendor**, **Admin**).
- Guarantee transactional inventory integrity during concurrent checkouts and cancellations.
- Provide database-driven BI dashboards, RFM segmentation, product recommendations, and demand forecasting via **FastAPI**.
- Harden security, optimize query performance, validate against `100,000+` transactions, and prepare a **$0/month** cloud deployment blueprint.

## 3. Technology Stack
- **Web & Auth:** Django 5.2, `django-axes`, `django-csp`, WhiteNoise (`CompressedStaticFilesStorage`)
- **Analytics API:** FastAPI 3.0, Uvicorn, Pydantic
- **Data & Cache:** PostgreSQL 16 (Neon / local), Upstash Redis (`rediss://` TLS) + `LocMemCache` fallback
- **Media:** Cloudinary (`django-cloudinary-storage`)
- **Visualization & Testing:** Plotly, MLflow, `pytest` (`349` tests), Playwright, Locust

## 4. Architecture & Main Workflows
- **Dual-Service Architecture:** Django (`web`) serves SSR storefronts, vendor portals, and admin dashboards; FastAPI (`fastapi`) serves JSON analytics APIs (`/api/v1/analytics/*`) using shared Django ORM models and Redis cache.
- **Customer:** Browse/search/filter → cart → `select_for_update()` checkout → payment record → order tracking / cancellation stock restoration.
- **Vendor:** Onboarding application → admin approval → product & image CRUD → inventory & order item fulfillment → vendor-scoped analytics.
- **Admin:** Vendor approvals, user/product/order governance, executive BI KPIs, audit logs, PDF/Excel exports.

## 5. Security & Performance Highlights (Verified)
- **Security (Phase 2):** Eliminated raw email/PK Bearer impersonation; added HMAC-SHA256 signed tokens (`POST /api/v1/auth/token`), dedicated `FASTAPI_API_KEY`, env-whitelisted CORS, real `SELECT 1` DB health checks (`/api/health` & `/system-status`), and removed hardcoded `85.0` forecast accuracy fallbacks.
- **Optimization (Phase 3 & 6):** Cut recommendation queries by **72.7%–81.8%** (`11 → 2` and `11 → 3` queries), switched vendor inventory to SQL aggregation, and added KPI caching with checkout/cancellation cache invalidation.
- **Testing & Load (Phase 5 & 6):** **`349 passed, 0 failed, 0 skipped`** (`16.04s`); `100,000` isolated synthetic orders generated in `49.18s` (`2,147.54 orders/sec`); Locust Stage 1 (`50` users) achieved **`180 ms` P95** (`0.00%` errors) and Stage 2–3 (`100`–`250` users) completed with `0.00%` failures on local 1-worker SQLite.

## 6. Verified vs. Pending Validation
- **Verified Locally:** Full `349`-test suite, Django `check` & `makemigrations --check`, Playwright responsive (`360px`–`1920px`) & Light/Dark theme checks, Neon DB migrations, Cloudinary ping, `100k` synthetic SQLite benchmark, local Locust (`50`/`100`/`250` users).
- **Pending Validation:** Live Render staging deploy, local `docker build`, Upstash `rediss://` live ping, multi-client PostgreSQL `select_for_update()` concurrency stress test, and formal live-user UAT (`>= 85%`).
