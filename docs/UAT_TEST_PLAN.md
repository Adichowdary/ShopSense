# ShopSense User Acceptance Testing (UAT) Plan

**Execution Status:** `PENDING` (Not yet conducted with live end-users)

---

## 1. Objectives

Validate end-to-end business workflows across **Customer**, **Vendor**, and **Admin** roles in a staging/pre-production environment prior to production launch.

---

## 2. Test Scenarios

### 2.1 Customer Role
| ID | Scenario | Steps | Expected Result | Status |
|----|----------|-------|-----------------|--------|
| UAT-C01 | Registration & Login | Register at `/accounts/register/`, log in at `/accounts/login/` | Account created with `CUSTOMER` role; redirected to storefront | PENDING |
| UAT-C02 | Browse & Search | Filter products by category & search keyword | Matching active products shown with INR (`₹`) pricing | PENDING |
| UAT-C03 | Cart & Checkout | Add product, enter address, place order | Order created (`ORD...`), stock deducted, `StockMovement` (`SALE`) recorded | PENDING |
| UAT-C04 | Order Cancellation | Cancel an eligible order | Order marked `CANCELLED`, inventory restored via `CANCELLATION` movement | PENDING |

### 2.2 Vendor Role
| ID | Scenario | Steps | Expected Result | Status |
|----|----------|-------|-----------------|--------|
| UAT-V01 | Vendor Portal Contrast & Currency | Log in as vendor, inspect Dashboard, Products, Inventory, Orders | High-contrast light theme, black readable text, all amounts in `₹` | PENDING |
| UAT-V02 | Add & Edit Product | Create product with SKU, INR price, stock quantity | Product saved and visible in vendor catalog | PENDING |
| UAT-V03 | Tenant Isolation | Attempt to access another vendor's product/analytics | `403 Forbidden` / access denied | PENDING |
| UAT-V04 | Order Fulfillment | Update vendor order item to `SHIPPED` / `DELIVERED` | Status updated and logged | PENDING |

### 2.3 Admin Role
| ID | Scenario | Steps | Expected Result | Status |
|----|----------|-------|-----------------|--------|
| UAT-A01 | Vendor Approval | Approve a pending `VendorApplication` | `VendorProfile` created, user role updated to `VENDOR`, `AuditLog` entry written | PENDING |
| UAT-A02 | BI Dashboard & Exports | Open `/dashboard/bi/`, filter date range, export PDF & Excel | Plotly charts render; valid `.pdf` and `.xlsx` files download | PENDING |
| UAT-A03 | System Health Check | Request `GET /system-status` and `GET /api/v1/analytics/executive/kpis` | `200 OK` with healthy status and accurate KPIs | PENDING |
