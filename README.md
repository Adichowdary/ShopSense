# ShopSense – Multi-Vendor E-Commerce & Analytics Platform

ShopSense is a production-ready multi-vendor e-commerce marketplace and Business Intelligence platform built with **Django 5.2**, **FastAPI 3.0**, **PostgreSQL**, **Plotly**, **MLflow**, and **Locust**, standardized on **INR (`₹`)** currency.

---

## Key Capabilities

- **Multi-Role Platform:** Customer storefront, Vendor portal (multi-tenant isolated), and Admin BI & governance dashboard.
- **Transactional Integrity:** Atomic checkout with `select_for_update()` inventory locking, automatic cancellation stock restoration, and an append-only `StockMovement` audit ledger.
- **FastAPI Analytics Engine (`api/main.py`):** 7 analytical routers (`vendor`, `forecast`, `customers`, `recommendations`, `revenue`, `benchmarking`, `executive`) with OpenAPI Swagger (`/docs`).
- **ML & BI Intelligence:** Holt-Winters demand forecasting, RFM customer segmentation, 4-strategy product recommendations, inventory turnover analytics, and PDF/Excel report exports.
- **Data Quality & Observability:** Automated validation suite (`analytics/validation.py`), `GET /system-status` health check, and centralized `ProductionConfig` (`config/production_config.py`).

---

## Quick Start (Local Development)

```powershell
# 1. Activate virtual environment
.venv\Scripts\Activate.ps1

# 2. Run Django server
.venv\Scripts\python.exe manage.py runserver

# 3. Run FastAPI analytics engine
.venv\Scripts\uvicorn.exe api.main:app --host 127.0.0.1 --port 8001

# 4. Run automated test suite
.venv\Scripts\pytest.exe tests/ --tb=no -q
```

---

## Documentation

- [Project Architecture](docs/PROJECT_ARCHITECTURE.md)
- [Database Documentation](docs/DATABASE_DOCUMENTATION.md)
- [API Documentation](docs/API_DOCUMENTATION.md)
- [Analytics & ML Model Documentation](docs/ANALYTICS_MODEL_DOCUMENTATION.md)
- [Deployment Guide](docs/DEPLOYMENT_GUIDE.md)
- [Admin Operational Manual](docs/ADMIN_OPERATIONAL_MANUAL.md)
- [Vendor Operational Manual](docs/VENDOR_OPERATIONAL_MANUAL.md)
- [Testing Guide](docs/TESTING_GUIDE.md)
- [Troubleshooting Guide](docs/TROUBLESHOOTING.md)
- [UAT Test Plan](docs/UAT_TEST_PLAN.md) & [UAT Report](docs/UAT_REPORT.md)
- [Milestone 4 Final Report](reports/MILESTONE_4_FINAL_REPORT.md)
