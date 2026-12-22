# ShopSense – Admin Categories, Admin Settings & Customer Settings Implementation Report

**Date:** 2026-12-08  
**Status:** Implemented & Verified (`358 passed` in `pytest`)

---

## 1. Features Implemented

### A. Admin Category Management (`/dashboard/categories/`)
- Unlocked the **Categories** link in the Admin Dashboard sidebar (`templates/dashboard/base_dashboard.html`) for authorized administrators.
- Implemented paginated category listing (`15` per page), search (`name`, `slug`, `description`), status filter (`active`/`inactive`), hierarchy filter, and product count annotations.
- Added category creation, editing, detail view (showing subcategories and linked products), and POST-only activation/deactivation toggle.
- Enforced unique case-insensitive category names and slugs, auto-slug generation when left blank, image format/size validation (`jpg`, `jpeg`, `png`, `webp`, `gif`; max `5 MB`), circular-hierarchy prevention, and deletion protection when products or subcategories are linked.
- Preserved deactivated categories on existing product edit forms (`ProductForm`) so historical product-category links never break.

### B. Admin Settings (`/dashboard/settings/`)
- Replaced the placeholder Settings page with a database-persisted `SiteSettings` singleton covering:
  - **General Settings:** Store name, description, contact email, contact phone, and store logo upload (with image validation).
  - **Store, Order & Inventory Settings:** Default currency (`INR`), tax rate `%`, flat shipping rate, free shipping threshold, auto-confirm orders, customer cancellation toggle, default low-stock threshold, and backorder toggle.
  - **Customer Settings:** Customer registration toggle (enforced in `accounts.views.RegistrationView`), checkout delivery address requirement, and account deletion request toggle.
  - **Notification Settings:** Email notifications, admin new-order alerts, vendor new-order alerts, and low-stock alert toggles.
  - **Admin Account & Security:** Quick links to Admin Profile Edit & Change Password, plus read-only security posture badges.
- Never exposes `SECRET_KEY`, `FASTAPI_API_KEY`, `DATABASE_URL`, Cloudinary secrets, or environment variables.

### C. Customer Account Settings (`/accounts/settings/`)
- Added an authenticated **Settings** entry point in the customer navigation (`templates/storefront/base_storefront.html`) and customer dashboard (`templates/accounts/profile.html`), keeping public login pages clean.
- Implemented five sections in a responsive, dark-mode-compatible interface:
  - **My Profile:** First name, last name, unique lowercase email, and phone number updates.
  - **Security:** Password change requiring the current password and Django password validation, preserving session authentication (`update_session_auth_hash`).
  - **My Addresses:** List, create, edit, set-default, and delete saved delivery addresses while preserving `validate_shipping_address_data` checkout validation.
  - **Notifications:** Order updates, promotional emails, and security alerts persisted in `CustomerAccountSettings`.
  - **Privacy & Account:** Recommendation activity and marketing consent toggles, plus a password-and-checkbox-confirmed account deletion request that flags `deletion_requested=True` without deleting `Order` or `Payment` records.

---

## 2. Files Changed & Added

### Modified Files
- [accounts/models.py](file:///c:/Users/adich/OneDrive/Desktop/infosys%20project/accounts/models.py) — Added `CustomerAccountSettings` model.
- [accounts/forms.py](file:///c:/Users/adich/OneDrive/Desktop/infosys%20project/accounts/forms.py) — Added `CustomerProfileSettingsForm`, `CustomerNotificationSettingsForm`, `CustomerPrivacySettingsForm`, `AccountDeletionRequestForm`, and `CustomerAddressForm`.
- [accounts/views.py](file:///c:/Users/adich/OneDrive/Desktop/infosys%20project/accounts/views.py) — Added registration toggle check in `RegistrationView`, plus `CustomerSettingsView`, `CustomerAddressCreateView`, `CustomerAddressUpdateView`, `CustomerAddressDeleteView`, and `CustomerAddressDefaultView`.
- [accounts/urls.py](file:///c:/Users/adich/OneDrive/Desktop/infosys%20project/accounts/urls.py) — Added `/accounts/settings/` and `/accounts/settings/addresses/...` routes.
- [catalog/forms.py](file:///c:/Users/adich/OneDrive/Desktop/infosys%20project/catalog/forms.py) — Enhanced `CategoryForm` (unique name/slug, auto-slug, image validation) and preserved deactivated categories on `ProductForm` edit.
- [dashboard/urls.py](file:///c:/Users/adich/OneDrive/Desktop/infosys%20project/dashboard/urls.py) — Added `/dashboard/categories/...` routes.
- [dashboard/views.py](file:///c:/Users/adich/OneDrive/Desktop/infosys%20project/dashboard/views.py) — Extended `AdminSettingsView` with GET/POST persistence for `SiteSettings`.
- [templates/dashboard/base_dashboard.html](file:///c:/Users/adich/OneDrive/Desktop/infosys%20project/templates/dashboard/base_dashboard.html) — Enabled Admin Categories sidebar link.
- [templates/dashboard/settings.html](file:///c:/Users/adich/OneDrive/Desktop/infosys%20project/templates/dashboard/settings.html) — Replaced placeholder with full Admin Settings UI.
- [templates/accounts/profile.html](file:///c:/Users/adich/OneDrive/Desktop/infosys%20project/templates/accounts/profile.html) — Added `Settings` button in authenticated customer header.
- [templates/storefront/base_storefront.html](file:///c:/Users/adich/OneDrive/Desktop/infosys%20project/templates/storefront/base_storefront.html) — Added `Settings` link in authenticated storefront navigation.

### Added Files
- [dashboard/models.py](file:///c:/Users/adich/OneDrive/Desktop/infosys%20project/dashboard/models.py) — `SiteSettings` singleton model.
- [dashboard/forms.py](file:///c:/Users/adich/OneDrive/Desktop/infosys%20project/dashboard/forms.py) — `SiteSettingsForm`.
- [catalog/category_views.py](file:///c:/Users/adich/OneDrive/Desktop/infosys%20project/catalog/category_views.py) — Admin Category Management CBVs.
- [templates/dashboard/categories/list.html](file:///c:/Users/adich/OneDrive/Desktop/infosys%20project/templates/dashboard/categories/list.html)
- [templates/dashboard/categories/form.html](file:///c:/Users/adich/OneDrive/Desktop/infosys%20project/templates/dashboard/categories/form.html)
- [templates/dashboard/categories/detail.html](file:///c:/Users/adich/OneDrive/Desktop/infosys%20project/templates/dashboard/categories/detail.html)
- [templates/accounts/settings.html](file:///c:/Users/adich/OneDrive/Desktop/infosys%20project/templates/accounts/settings.html)
- [templates/accounts/address_form.html](file:///c:/Users/adich/OneDrive/Desktop/infosys%20project/templates/accounts/address_form.html)
- [tests/test_admin_categories_and_settings.py](file:///c:/Users/adich/OneDrive/Desktop/infosys%20project/tests/test_admin_categories_and_settings.py)

---

## 3. Database Model Changes & Migrations Created

| App | Model | Migration |
|---|---|---|
| `dashboard` | `SiteSettings` | `dashboard/migrations/0001_initial.py` |
| `accounts` | `CustomerAccountSettings` | `accounts/migrations/0002_customeraccountsettings.py` |

---

## 4. Permissions & Security Controls Implemented

- **Admin Categories & Admin Settings:** Protected by `LoginRequiredMixin` and `can_access_admin_dashboard()` (`ADMIN` role + active + staff). Customers and vendors are denied access and redirected.
- **Customer Account Settings & Addresses:** Protected by `LoginRequiredMixin`. Address edit, set-default, and delete queries filter strictly by `Address.objects.filter(user=request.user)`, returning `404` on cross-user IDOR attempts.
- **CSRF & Validation:** All POST forms include `{% csrf_token %}` and server-side Django form/model validation; password changes and deletion requests verify `current_password`.

---

## 5. Tests Executed & Actual Results

| Check / Command | Actual Result |
|---|---|
| `.venv\Scripts\python.exe -m pytest tests/test_admin_categories_and_settings.py --tb=short -v` | **`5 passed in 4.57s`** (`0 failed`, `0 skipped`) |
| `.venv\Scripts\python.exe -m pytest tests/ --tb=short -q` | **`358 passed in 29.12s`** (`0 failed`, `0 skipped`) |
| `.venv\Scripts\python.exe manage.py check` | `System check identified no issues (0 silenced).` |
| `.venv\Scripts\python.exe manage.py makemigrations --check --dry-run` | `No changes detected` |
| `git diff --check` | Exited `0` (no whitespace/conflict marker issues) |

---

## 6. Known Limitations

- The local development `db.sqlite3` file had pre-existing tables created without recorded initial migration rows (`contenttypes.0001_initial` already existed), so `manage.py migrate` was not forced on `db.sqlite3`; all migrations were verified end-to-end on the clean `pytest` database (`358 passed`).
- Staging/production databases (Neon/Supabase) were intentionally not modified.
