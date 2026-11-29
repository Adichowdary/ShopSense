# ShopSense Admin Operational Manual

---

## 1. Accessing the Admin Portal

- **Login URL:** `/accounts/login/` (requires `role = ADMIN` and `is_staff = True`).
- **Admin Dashboard:** `/dashboard/`
- **BI Overview:** `/dashboard/bi/`

---

## 2. Vendor Onboarding & Governance

1. Navigate to **Vendor Applications** (`/dashboard/applications/`).
2. Review submitted `business_name`, `tax_id` (GST/PAN), address, logo, and banner.
3. Actions:
   - **Approve:** Creates `VendorProfile`, assigns `VENDOR` role, logs `VENDOR_APPROVED` in `AuditLog`.
   - **Request More Info:** Moves status to `MORE_INFO` with admin notes.
   - **Reject:** Marks application `REJECTED`.

---

## 3. Business Intelligence (BI) Dashboards

| View | Path | Key Metrics |
|------|------|-------------|
| **BI Overview** | `/dashboard/bi/` | Revenue (₹), Orders, AOV, Inventory Value (₹), Forecast Accuracy %, Category Donut, Revenue Timeseries |
| **Customer Intelligence** | `/dashboard/bi/customers/` | RFM Segments, CLV, Repeat Purchase Rate |
| **Inventory Intelligence** | `/dashboard/bi/inventory/` | Available vs Reserved vs Damaged Stock, Movement Analytics, Low-Stock Alerts |
| **Recommendation Intelligence** | `/dashboard/bi/recommendations/` | Precision@K, Catalog Coverage %, Strategy Distribution |

---

## 4. Exporting Reports

Use the Export buttons on `/dashboard/bi/` or call `/dashboard/bi/export/`:
- **PDF Report:** `?format=pdf&report=revenue|customers|inventory|recommendations`
- **Multi-Sheet Excel Workbook:** `?format=excel`

---

## 5. Security & Health Monitoring

- **Brute-Force Protection:** `django-axes` locks accounts after `AXES_FAILURE_LIMIT` (default `5`) failed attempts.
- **Audit Logs:** Sensitive admin actions are recorded in `vendors.AuditLog` with user, IP address, and timestamp.
- **System Health:** Monitor `GET /system-status` for database, cache, static files, disk, and memory status.
