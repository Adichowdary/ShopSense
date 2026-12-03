# ShopSense User Acceptance Testing (UAT) Execution Package

**Status:** `PENDING` (No genuine UAT responses have been collected yet. Do not enter synthetic responses.)  
**Target:** `>= 85%` satisfaction across marketplace Administrators and Vendors.

---

## 1. Pre-UAT Setup Instructions
1. Use an isolated staging environment (or local dev server with non-production test accounts).
2. Provision at least **1 Admin account** and **2 Vendor accounts** (plus 1 Customer account for end-to-end verification).
3. Do not run UAT against live production customer records.

---

## 2. Step-by-Step Test Scenarios

### Administrator Scenarios
| ID | Scenario | Steps | Expected Result | Pass / Fail |
|---|---|---|---|---|
| **UAT-A01** | Vendor Onboarding Approval | Open `/dashboard/` -> review pending vendor application -> approve vendor | Vendor profile becomes active and can sign in to `/vendors/dashboard/` | `[ ]` |
| **UAT-A02** | Executive BI & Charts | Open `/dashboard/` -> inspect KPI cards, revenue charts, low-stock alerts | KPIs reflect real DB orders/inventory; charts render in Light & Dark modes | `[ ]` |
| **UAT-A03** | Report Exports & Health | Export PDF/Excel report; visit `/system-status` and FastAPI `/api/health` | Export downloads cleanly; health endpoints return HTTP `200` (`healthy`) | `[ ]` |

### Vendor Scenarios
| ID | Scenario | Steps | Expected Result | Pass / Fail |
|---|---|---|---|---|
| **UAT-V01** | Portal Contrast & Navigation | Sign in -> open `/vendors/dashboard/` on desktop and mobile | Navy sidebar, white cards, dark readable text, no clipped buttons | `[ ]` |
| **UAT-V02** | Product & Image Management | Create product (`/vendors/products/create/`), upload image, edit price | Product saves, image renders properly, updates persist | `[ ]` |
| **UAT-V03** | Inventory & Order Processing | Update stock (`/vendors/inventory/`), view/update vendor order items | Stock updates accurately; vendor cannot view/edit another vendor's items | `[ ]` |
| **UAT-V04** | Vendor Analytics & Reports | Open `/vendors/analytics/` and `/vendors/reports/` | Sales, top products, and inventory metrics match vendor's orders only | `[ ]` |

---

## 3. Rating Questionnaire (1–5 Scale)
Rate each statement from **1 (Strongly Disagree)** to **5 (Strongly Agree)**:

1. **Usability & Visual Clarity:** Navigation, forms, tables, and Light/Dark themes are clear and easy to use. `[ 1 / 2 / 3 / 4 / 5 ]`
2. **Workflow Completeness:** All required role tasks (approvals, product/inventory updates, order tracking) work end-to-end. `[ 1 / 2 / 3 / 4 / 5 ]`
3. **Data & Analytics Accuracy:** Revenue, order counts, and stock alerts match actual test transactions. `[ 1 / 2 / 3 / 4 / 5 ]`
4. **Performance & Responsiveness:** Pages and dashboards load smoothly on both desktop and mobile. `[ 1 / 2 / 3 / 4 / 5 ]`
5. **Overall Satisfaction:** Overall readiness of ShopSense for marketplace operations. `[ 1 / 2 / 3 / 4 / 5 ]`

---

## 4. Feedback Form
- **Reviewer Role:** `[ ] Administrator` `[ ] Vendor`
- **Reviewer Name / ID:** `______________________`
- **Date:** `____-__-__`
- **Defects Found:** `______________________________________________________`
- **Suggested Improvements:** `____________________________________________`

---

## 5. Satisfaction Calculation Method & Results Template

$$\text{Satisfaction (\%)} = \frac{\sum \text{All Question Scores}}{5 \times \text{Total Questions Answered}} \times 100$$

| Participant ID | Role | Q1 | Q2 | Q3 | Q4 | Q5 | Avg Score (/5) | Satisfaction % | Status |
|---|---|---:|---:|---:|---:|---:|---:|---:|---|
| *Pending* | Admin | — | — | — | — | — | — | — | `PENDING` |
| *Pending* | Vendor 1 | — | — | — | — | — | — | — | `PENDING` |
| *Pending* | Vendor 2 | — | — | — | — | — | — | — | `PENDING` |
| **Overall** | **All** | — | — | — | — | — | — | **PENDING (`Target >= 85%`)** | **NOT COMPLETE** |
