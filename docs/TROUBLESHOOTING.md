# ShopSense Troubleshooting Guide

---

## 1. Database Issues

| Symptom | Cause | Resolution |
|---------|-------|------------|
| `connection refused` on port `5432` | Local PostgreSQL not running or `.env` points to localhost | Start PostgreSQL or set `DB_ENGINE=django.db.backends.sqlite3` in `.env` for local dev |
| `sqlite3.OperationalError: database table is locked` in FastAPI tests | Starlette `TestClient` runs in a worker thread while pytest holds an uncommitted SQLite transaction | Decorate the test with `@pytest.mark.django_db(transaction=True)` |
| `QuerySet.iterator() after prefetch_related()` ValueError | Django requires explicit `chunk_size` when combining `prefetch_related` with `iterator()` | Pass `chunk_size=1000` to `.iterator(chunk_size=1000)` |

---

## 2. Authentication & Security Issues

| Symptom | Cause | Resolution |
|---------|-------|------------|
| Account locked out after 5 failed attempts | `django-axes` & `User.increment_failed_login()` lockout (15 min) | Wait 15 minutes or reset via Django admin / `python manage.py axes_reset` |
| `403 Forbidden` on FastAPI `/api/v1/analytics/*` | Missing admin/vendor role or inactive `VendorProfile` | Ensure user has `ADMIN` (`is_staff=True`) or active `VENDOR` with `VendorProfile.is_active=True` |
| Playwright/form login fails on `email` selector | Django `AuthenticationForm` renders input with `name="username"` | Target `input[name="username"]` |

---

## 3. Static Files & UI Contrast

| Symptom | Cause | Resolution |
|---------|-------|------------|
| Vendor portal shows stale dark CSS | Browser cached older stylesheet | Hard-refresh (`Ctrl+Shift+R`) and verify `?v=3` cache-busting query param in `base_vendor.html` |
| Missing static assets in production | `collectstatic` not run | Execute `python manage.py collectstatic --noinput` |

---

## 4. Git & Windows Environment

| Symptom | Cause | Resolution |
|---------|-------|------------|
| `index.lock` permission error during `git commit` | OneDrive sync lock in workspace | Close background file watchers or retry git operation cleanly |
| `&&` fails in PowerShell | Older Windows PowerShell syntax | Use `;` to chain commands in PowerShell |
