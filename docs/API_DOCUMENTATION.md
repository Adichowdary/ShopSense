# ShopSense API Documentation

ShopSense exposes two complementary HTTP interfaces:
1. **Django Web & Health Endpoints** (Port `8000`)
2. **FastAPI Analytics Engine** (Port `8001`, OpenAPI Swagger at `/docs`, ReDoc at `/redoc`)

---

## 1. Authentication & Authorization (FastAPI)

FastAPI endpoints integrate directly with Django's `accounts.User` via `api/auth.py`:
- **Session Cookie:** `sessionid`
- **Bearer Token:** `Authorization: Bearer <user_email_or_id>`
- **Header Auth (Testing/Internal):** `X-User-Email: <email>` or `X-API-Key: <SECRET_KEY>`

| Role Guard | Allowed Roles |
|------------|---------------|
| `require_admin` | `ADMIN` (`can_access_admin_dashboard()`) |
| `require_vendor` | `VENDOR` with active `VendorProfile` |
| `require_admin_or_vendor` | `ADMIN` or active `VENDOR` (vendors restricted to own `vendor_id`) |

---

## 2. System Health Endpoints

| Method | Path | Auth | Description |
|--------|------|------|-------------|
| `GET` | `/system-status` (Django) | Public | Checks DB connectivity, cache, static files, disk space, and memory; returns `200` (`healthy`) or `503` (`unhealthy`) |
| `GET` | `/api/health` (FastAPI) | Public | Lightweight FastAPI liveness probe |

---

## 3. FastAPI Analytical Endpoints

All analytical routers are mounted under both `/api/v1/analytics` and `/api/analytics`.

### 3.1 Executive Analytics (`api/routers/executive.py`)
| Method | Endpoint | Auth | Description |
|--------|----------|------|-------------|
| `GET` | `/api/v1/analytics/executive/kpis` | Admin | Unified KPIs (INR): `total_revenue`, `total_orders`, `average_order_value`, MoM `growth`, `top_5_products`, `top_5_vendors`, `customer_acquisition`, `inventory_health`, `forecast_accuracy` |

### 3.2 Vendor Analytics (`api/routers/vendor.py`)
| Method | Endpoint | Auth | Query Params | Description |
|--------|----------|------|--------------|-------------|
| `GET` | `/api/v1/analytics/vendor/summary` | Admin/Vendor | `vendor_id` (optional) | Sales, orders, units sold, active products, AOV |
| `GET` | `/api/v1/analytics/vendor/products` | Admin/Vendor | `vendor_id`, `limit` (1-100), `offset` | Paginated product sales & stock |
| `GET` | `/api/v1/analytics/vendor/inventory` | Admin/Vendor | `vendor_id` | On-hand, available, reserved, low-stock & out-of-stock counts |

### 3.3 Revenue Analytics (`api/routers/revenue.py`)
| Method | Endpoint | Auth | Query Params | Description |
|--------|----------|------|--------------|-------------|
| `GET` | `/api/v1/analytics/revenue/daily` | Admin | `days` (7-180) | Daily revenue & order timeseries |
| `GET` | `/api/v1/analytics/revenue/monthly` | Admin | `months_in_days` (60-730) | Monthly revenue & order timeseries |
| `GET` | `/api/v1/analytics/revenue/growth` | Admin | — | Current vs previous 30-day revenue & order growth % |
| `GET` | `/api/v1/analytics/revenue/trends` | Admin | — | Category-level sales & revenue breakdown |
| `GET` | `/api/v1/analytics/revenue/top-products` | Admin | `limit` (1-50) | Top-selling products across marketplace |

### 3.4 Demand Forecasting (`api/routers/forecast.py`)
| Method | Endpoint | Auth | Description |
|--------|----------|------|-------------|
| `GET` | `/api/v1/analytics/forecast/{sku}` | Admin/Vendor | Holt-Winters daily demand predictions for SKU (`horizon_days`) |
| `GET` | `/api/v1/analytics/forecast/accuracy` | Admin | Overall forecast accuracy & WAPE metrics |
| `GET` | `/api/v1/analytics/forecast/replenishment` | Admin/Vendor | Reorder point & suggested replenishment quantities |

### 3.5 Customer Intelligence (`api/routers/customers.py`)
| Method | Endpoint | Auth | Description |
|--------|----------|------|-------------|
| `GET` | `/api/v1/analytics/customers/segments` | Admin | RFM customer segment distribution & spend |
| `GET` | `/api/v1/analytics/customers/behavior` | Admin | CLV, repeat purchase rate, average spend, frequency |

### 3.6 Product Recommendations (`api/routers/recommendations.py`)
| Method | Endpoint | Auth | Description |
|--------|----------|------|-------------|
| `GET` | `/api/v1/analytics/recommendations/popular` | Admin/Vendor | Popular best-seller recommendations |
| `GET` | `/api/v1/analytics/recommendations/metrics` | Admin | Precision@K and catalog coverage % |

### 3.7 Marketplace Benchmarking (`api/routers/benchmarking.py`)
| Method | Endpoint | Auth | Description |
|--------|----------|------|-------------|
| `GET` | `/api/v1/analytics/benchmarking/marketplace` | Admin | Total marketplace revenue, top vendors, order status breakdown |

---

## 4. Key Django Web Routes (`config/urls.py`)

| Prefix | App | Purpose |
|--------|-----|---------|
| `/` | `catalog.storefront_urls` | Customer storefront, search, product detail |
| `/accounts/` | `accounts.urls` | Login, registration, password reset, profile |
| `/vendors/` | `vendors.urls` | Vendor dashboard, products, inventory, orders, analytics, reports, settings |
| `/dashboard/` | `dashboard.urls` | Admin dashboard, vendor approvals, BI views, PDF/Excel export |
| `/catalog/` | `catalog.urls` | Catalog management |
| `/orders/` | `orders.urls` | Cart, checkout, customer & vendor order management |
| `/inventory/` | `inventory.urls` | Warehouse & stock operations |
