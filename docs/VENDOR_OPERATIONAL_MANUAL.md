# ShopSense Vendor Operational Manual

---

## 1. Vendor Portal Access

- **Login:** `/accounts/login/` using your registered vendor email and password.
- **Portal Navigation:** Dark navy sidebar (`#0F172A`) with high-contrast light content workspace (`#F5F7FA` / `#FFFFFF`) and INR (`₹`) currency formatting across all KPIs, tables, and forms.

---

## 2. Core Workflows

### 2.1 Vendor Dashboard (`/vendors/dashboard/`)
Displays store KPIs in INR (`₹`), order volume, recent orders, and revenue trends.

### 2.2 Product Management (`/vendors/products/`)
- **List & Filter:** Search by product name/SKU, filter by status (`DRAFT`, `ACTIVE`, `INACTIVE`, `OUT_OF_STOCK`).
- **Add / Edit Product:** Configure pricing (`price`, `compare_at_price`, `cost_price` in INR), SKU, category, description, and product images.

### 2.3 Inventory Management (`/vendors/inventory/`)
- View on-hand, reserved, and available stock per SKU.
- Status indicators: In-Stock (Green), Low-Stock (Orange, `<= low_stock_threshold`), Out-of-Stock (Red, `<= 0`).

### 2.4 Order Fulfillment (`/vendors/orders/`)
- View customer orders containing your products (strict multi-tenant isolation: you only see your own `OrderItem`s).
- Update item fulfillment status (`CONFIRMED` → `PROCESSING` → `SHIPPED` → `DELIVERED`).

### 2.5 Sales Analytics & Reports (`/vendors/analytics/`, `/vendors/reports/`)
- Track product-level units sold, revenue in INR, and store performance trends.

### 2.6 Store Profile & Settings (`/vendors/profile/`)
- Update business description, contact details, GST/PAN (`tax_id`), website, logo, and banner.
