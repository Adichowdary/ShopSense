# ShopSense – Multi-Vendor E-Commerce & Business Intelligence Platform

ShopSense is a multi-vendor e-commerce marketplace and Business Intelligence (BI) platform built with **Django 5.2**, **FastAPI 3.0**, **PostgreSQL (Neon / Supabase)**, **Redis (Upstash)**, **Cloudinary**, **WhiteNoise**, and **Locust**, standardized on **INR (`₹`)** currency.

---

## Live Staging Deployment (Render + Neon)

- **Storefront & Portals:** https://shopsense-web.onrender.com/
- **Login (Admin / Vendor / Customer):** https://shopsense-web.onrender.com/accounts/login/
- **FastAPI Analytics Docs:** https://shopsense-api-s6w8.onrender.com/docs

*(Hosted on Render Free tier — if idle for 15+ minutes, the first request may take ~30–50 seconds to wake up.)*

---

## Key Features & User Roles

- **Customer Storefront (`catalog`, `orders`, `accounts`):**
  - Registration, login, profile management, address book, product search & category/stock filtering, shopping cart, atomic checkout (`select_for_update()`), order history/tracking, and self-service cancellation.
  - Classic Heritage Light Mode (`#F5F1E8` / `#202C38`), Strict Dark Mode (`#111827`), 3D Autumn/Winter Hero Showcase, and homepage-only 3D snowstorm animation.
- **Vendor Portal (`vendors`):**
  - Vendor onboarding/application, multi-tenant isolated product CRUD, Cloudinary/local image uploads, inventory management, order item fulfillment, sales reports, and vendor-scoped analytics.
- **Admin & Executive BI Dashboard (`dashboard`, `inventory`, `api`):**
  - Vendor application approvals, user/product/order/inventory monitoring, audit logs, executive KPIs, RFM customer segmentation, 4-strategy product recommendations, Holt-Winters/exponential demand forecasting, and PDF/Excel report exports.

---

## Technology Stack

| Layer | Technology |
|---|---|
| **Web Framework** | Django 5.2 (`accounts`, `vendors`, `dashboard`, `catalog`, `orders`, `inventory`) |
| **Analytics API** | FastAPI + Uvicorn + Pydantic (`api/main.py`, 7 routers) |
| **Database** | PostgreSQL 16 (Neon / local) via `psycopg2-binary` & `dj-database-url`; SQLite for isolated tests |
| **Cache** | Upstash Redis (`rediss://` TLS) via `django-redis`, with `LocMemCache` fallback |
| **Static & Media** | WhiteNoise (`CompressedStaticFilesStorage`) + Cloudinary (`django-cloudinary-storage`) |
| **Security** | `django-axes`, `django-csp`, HMAC-SHA256 signed FastAPI Bearer tokens, HSTS/HTTPS headers |
| **Testing & Load** | `pytest`, `pytest-django`, `FastAPI TestClient`, Playwright, `Locust` |

---

## Architecture Overview

ShopSense runs **Django (`web`)** for server-rendered storefront, vendor, and admin portals alongside **FastAPI (`fastapi`)** for JSON analytical APIs, sharing the same PostgreSQL database, Django ORM models, and Redis cache. See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for full Mermaid diagrams.

---

## Installation & Local Setup

```powershell
# 1. Clone and activate virtual environment
python -m venv .venv
.venv\Scripts\Activate.ps1

# 2. Install dependencies
.venv\Scripts\pip.exe install -r requirements.txt

# 3. Configure environment variables (never commit .env)
copy .env.example .env

# 4. Run database migrations & collect static files
.venv\Scripts\python.exe manage.py migrate
.venv\Scripts\python.exe manage.py collectstatic --noinput

# 5. Start Django (port 8000) and FastAPI (port 8001)
.venv\Scripts\python.exe manage.py runserver 127.0.0.1:8000
.venv\Scripts\uvicorn.exe api.main:app --host 127.0.0.1 --port 8001
```

### Key Environment Variables (`.env.example`)
- **Core:** `ENVIRONMENT`, `DEBUG`, `SECRET_KEY`, `ALLOWED_HOSTS`, `CSRF_TRUSTED_ORIGINS`
- **Database:** `DATABASE_URL` (e.g. Neon `?sslmode=require`) + `DB_SSLMODE_REQUIRE`, or `DB_ENGINE`/`DB_NAME`/`DB_USER`/`DB_PASSWORD`/`DB_HOST`/`DB_PORT`
- **Cache:** `REDIS_URL` (`rediss://...` for Upstash TLS), `ANALYTICS_CACHE_TTL`
- **Media:** `CLOUDINARY_CLOUD_NAME`, `CLOUDINARY_API_KEY`, `CLOUDINARY_API_SECRET`
- **FastAPI Security:** `FASTAPI_PUBLIC_URL`, `FASTAPI_CORS_ORIGINS`, `FASTAPI_API_KEY`, `ALLOW_DEV_USER_EMAIL_AUTH` (`False` in production), `API_TOKEN_TTL_SECONDS`

---

## Testing & Verification

```powershell
# Full regression & integration suite (349 tests)
.venv\Scripts\python.exe -m pytest tests/ --tb=short -q

# Django system & migration checks
.venv\Scripts\python.exe manage.py check
.venv\Scripts\python.exe manage.py makemigrations --check --dry-run

# Isolated 100k synthetic benchmark (never touches production)
.venv\Scripts\python.exe data\generate_large_dataset.py --orders 100000 --seed 42
```

---

## Deployment Overview & Known Limitations

- **Free-Tier Target:** Render (`render.yaml` with `shopsense-web` + `shopsense-api`), Neon PostgreSQL, Upstash Redis, Cloudinary media, WhiteNoise static files. See [docs/DEPLOYMENT_GUIDE.md](docs/DEPLOYMENT_GUIDE.md) and [reports/PHASE7_DEPLOYMENT_READINESS.md](reports/PHASE7_DEPLOYMENT_READINESS.md).
- **Known Limitations:**
  - Render Free instances spin down after 15 minutes of inactivity and share 750 free hours/month with 512 MB RAM.
  - Live Render staging deployment, local `docker build`, multi-client PostgreSQL `select_for_update()` stress testing, and formal live-user UAT (`>= 85%`) are not yet completed.

---

## Documentation & Reports

- [System Architecture](docs/ARCHITECTURE.md)
- [API Documentation](docs/API_DOCUMENTATION.md)
- [Deployment Guide](docs/DEPLOYMENT_GUIDE.md)
- [Analytics & ML Documentation](docs/ANALYTICS_AND_ML.md)
- [User & Operations Manual](docs/USER_AND_OPERATIONS_MANUAL.md)
- [Performance Report](reports/PERFORMANCE_REPORT.md)
- [Phase 6 Integration Report](reports/PHASE6_INTEGRATION_REPORT.md)
- [Phase 7 Deployment Readiness](reports/PHASE7_DEPLOYMENT_READINESS.md)
- [Milestone 4 Final Evaluation](reports/MILESTONE4_FINAL_EVALUATION.md)
- [Phase 8 Final Completion Report](reports/PHASE8_FINAL_COMPLETION_REPORT.md)
