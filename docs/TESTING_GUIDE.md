# ShopSense Testing Guide

---

## 1. Test Stack

- **Runner:** `pytest` 9.1.1 with `pytest-django` 4.14.0
- **Settings Module:** `config.settings_test` (configured in `pytest.ini`, uses isolated SQLite & `DisableMigrations`)
- **Factories:** `factory-boy` (`UserFactory`, `AdminUserFactory`, `VendorUserFactory`, `CustomerUserFactory` in `tests/conftest.py`)
- **API Testing:** `fastapi.testclient.TestClient`
- **Load Testing:** `locust` (`locustfile.py`)

---

## 2. Running Tests

```powershell
# Run entire test suite
.venv\Scripts\pytest.exe tests/ -v

# Run concise summary
.venv\Scripts\pytest.exe tests/ --tb=no -q

# Run a specific test module
.venv\Scripts\pytest.exe tests\test_milestone4.py -v

# Run with coverage
.venv\Scripts\pytest.exe tests/ --cov=. --cov-report=term-missing
```

---

## 3. Test Categories

| Category | Test Files |
|----------|------------|
| Authentication & RBAC | `test_authentication.py` |
| Admin & BI Dashboards | `test_dashboard.py`, `test_bi_dashboard.py`, `test_report_exports.py` |
| Vendor Portal & Onboarding | `test_vendors.py`, `test_vendor_portal_upgrade.py` |
| Catalog & Storefront | `test_products.py`, `test_storefront_and_cart.py`, `test_storefront_integration_audit.py` |
| Orders & Inventory | `test_order_management.py`, `test_inventory_milestone2.py`, `test_workflows_and_consistency.py` |
| FastAPI & MLflow | `test_fastapi_analytics.py`, `test_mlflow_tracking.py` |
| Data Seeding & Benchmarks | `test_demo_data_seeder.py`, `test_import_demo_marketplace_data.py`, `test_performance_locust.py` |
| Milestone 4 Validation & Config | `test_milestone4.py` |

---

## 4. Writing New Tests

- Use `@pytest.mark.django_db` for standard Django ORM tests.
- Use `@pytest.mark.django_db(transaction=True)` when testing FastAPI `TestClient` against SQLite so worker threads can read committed rows without locking.
- Never run synthetic benchmarks against production databases.
