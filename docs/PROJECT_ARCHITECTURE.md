# ShopSense Project Architecture

**Platform:** ShopSense Multi-Vendor E-Commerce & Analytics Platform  
**Version:** 3.0.0 (Milestone 4)  
**Currency:** INR (`₹`)

---

## 1. High-Level Architecture

ShopSense combines a **Django 5.2** transactional web application with a **FastAPI 3.0** high-throughput analytical engine, sharing an authoritative relational database (PostgreSQL in production, SQLite in local dev/test) and a modular Python service layer (`inventory/services/`).

```mermaid
flowchart TB
    Client["Web Browser / API Client"] --> Nginx["Nginx Reverse Proxy"]
    Nginx -->|"Storefront, Vendor Portal, Admin BI"| Django["Django 5.2 (Gunicorn :8000)"]
    Nginx -->|"/api/v1/analytics/*"| FastAPI["FastAPI 3.0 (Uvicorn :8001)"]
    Django --> Services["Service Layer (inventory/services/, orders/services.py)"]
    FastAPI --> Services
    Services --> DB[("PostgreSQL / SQLite")]
    Services --> Cache[("Redis / Django Cache")]
    Services --> MLflow["MLflow Experiment Tracking"]
```

---

## 2. Module Responsibilities

| Module | Path | Purpose |
|--------|------|---------|
| **Accounts** | `accounts/` | Custom email-based `User` model (`ADMIN`, `VENDOR`, `CUSTOMER`), brute-force lockout (`increment_failed_login`), auth views & validators |
| **Vendors** | `vendors/` | `VendorApplication` onboarding workflow, `VendorProfile`, `AuditLog`, vendor portal views (INR formatted, light theme) |
| **Catalog** | `catalog/` | Hierarchical `Category` (cycle-safe), `Product`, `ProductImage`, `Inventory`, storefront views & product repository |
| **Orders** | `orders/` | `Cart`, `CartItem`, `Address`, `Order`, `OrderItem`, `Payment`, transactional checkout (`select_for_update()`), cancellation restock |
| **Inventory & Analytics** | `inventory/` | `Warehouse`, `WarehouseStock`, append-only `StockMovement` ledger, `StockTransfer`, alerts, replenishment, forecasting, RFM segmentation, recommendations, BI services |
| **Dashboard** | `dashboard/` | Admin dashboard, vendor approvals, Plotly BI views (`AdminBusinessIntelligenceView`, Customer/Inventory/Recommendation intelligence), PDF/Excel exports |
| **API** | `api/` | FastAPI routers (`vendor`, `forecast`, `customers`, `recommendations`, `revenue`, `benchmarking`, `executive`), Django-integrated RBAC |
| **Analytics Validation** | `analytics/` | Automated data quality checks (`analytics/validation.py`) for revenue, inventory, forecast accuracy, segmentation, recommendations, order totals |
| **Config** | `config/` | `settings.py`, `settings_staging.py`, `settings_test.py`, `production_config.py`, URL routing, `/system-status` health check |

---

## 3. Design Patterns Used

1. **Service Layer Pattern:** Business logic and heavy aggregations are encapsulated in `inventory/services/bi_services.py`, `orders/services.py`, and `forecast_services.py`, keeping Django views and FastAPI routers thin.
2. **Append-Only Audit Ledger:** `StockMovement` enforces immutability in `save()` and `delete()`, guaranteeing an auditable trail of every stock change.
3. **Pessimistic Row Locking:** Checkout uses `select_for_update()` inside `transaction.atomic()` to prevent overselling under concurrent requests.
4. **Multi-Tenant Vendor Isolation:** Vendor portal views and FastAPI `resolve_target_vendor()` strictly enforce that vendors can only view or mutate their own records.
5. **Repository Pattern:** `catalog/repository.py` abstracts storefront catalog queries and filtering.

---

## 4. Data Flow: Transactional Order to BI Analytics

```mermaid
sequenceDiagram
    participant C as Customer
    participant O as Orders Service
    participant I as Inventory Ledger
    participant DB as PostgreSQL
    participant BI as FastAPI / BI Views

    C->>O: Checkout Cart
    O->>DB: BEGIN TRANSACTION + select_for_update()
    O->>I: Deduct stock & append SALE StockMovement
    O->>DB: Create Order, OrderItems, Payment (INR)
    O->>DB: COMMIT
    BI->>DB: Aggregate qualified orders & StockMovement
    BI-->>C: Real-time KPIs & Plotly Visualizations
```
