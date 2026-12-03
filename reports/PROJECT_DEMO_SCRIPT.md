# ShopSense – Project Demo Script (10–12 Minutes)

## 1. Opening & Architecture (1.5 min)
- Introduce ShopSense: Django 5.2 multi-vendor marketplace + FastAPI 3.0 BI engine (`INR ₹`).
- Show [docs/ARCHITECTURE.md](../docs/ARCHITECTURE.md) diagram and explain `web` + `fastapi` sharing PostgreSQL, Redis, and Cloudinary.

## 2. Customer Storefront & Visual Polish (2.5 min)
- Open `http://127.0.0.1:8000/` in **Light Mode**: highlight the **Autumn / Winter Curated Edit** 3D Hero and homepage-only **3D Snowstorm**.
- Click the **Theme Toggle** to switch to **Dark Mode**; verify snowflake palette adaptation and card contrast.
- Navigate to `/products/`: verify snowstorm stays strictly on homepage, demonstrate category & `?stock=low_stock` filtering, and resize/open DevTools mobile (`360px`) to show clean wrapping.
- Add an item to Cart → Checkout → show order confirmation and inventory decrement.

## 3. Vendor Portal & Multi-Tenant Isolation (2.5 min)
- Sign in as a Vendor and open `/vendors/dashboard/`: point out the navy sidebar, white top nav, and high-contrast cards.
- Open `/vendors/products/` and `/vendors/inventory/`: demonstrate product/stock management.
- Briefly highlight that Vendor 1 cannot edit Vendor 2's products or query Vendor 2's FastAPI forecasts (`403 Forbidden`).

## 4. Admin BI Dashboard & FastAPI Swagger (3 min)
- Sign in as Admin and open `/dashboard/`: walk through real DB-driven KPIs, Plotly charts, and report exports.
- Open FastAPI Swagger UI (`http://127.0.0.1:8001/docs`):
  - Authenticate via `POST /api/v1/auth/token` to obtain a signed Bearer token.
  - Execute `GET /api/v1/analytics/executive/kpis` and `GET /api/health` (`database: connected`).

## 5. Engineering Proof & Honest Limitations (1.5 min)
- Show `pytest tests/ --tb=short -q` (`349 passed`), [reports/PERFORMANCE_REPORT.md](PERFORMANCE_REPORT.md) (`100k` synthetic benchmark + Locust `50`/`100`/`250` users), and [reports/FINAL_SIGNOFF_CHECKLIST.md](FINAL_SIGNOFF_CHECKLIST.md) (transparently noting pending Render staging, PostgreSQL concurrency stress test, and formal UAT).
