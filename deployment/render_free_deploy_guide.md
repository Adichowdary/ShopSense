# ShopSense Free Deployment Guide (Render + Neon + Upstash + Cloudinary + WhiteNoise)

This guide deploys **ShopSense** at **$0/month** while keeping **Django (`shopsense-web`)** and **FastAPI (`shopsense-api`)** as separate services and leaving your existing **Supabase** database untouched.

---

## 1. Provision Neon PostgreSQL (Database)
1. Sign in to [Neon](https://neon.tech) and create a new project (PostgreSQL 16).
2. Copy the **Pooled** or **Direct** connection string:
   ```text
   postgresql://<user>:<password>@<ep-host>.aws.neon.tech/<dbname>?sslmode=require
   ```
3. **Optional — Copy existing Supabase data without modifying Supabase:**
   - Never run destructive commands against Supabase. Use a read-only `pg_dump` from Supabase and restore into Neon:
     ```bash
     pg_dump --no-owner --no-acl "<SUPABASE_CONNECTION_STRING>" > shopsense_backup.sql
     psql "<NEON_DATABASE_URL>" < shopsense_backup.sql
     ```
   - Or if starting fresh on Neon, Render's `preDeployCommand` (`python manage.py migrate --noinput`) will apply all existing Django migrations safely.

---

## 2. Provision Upstash Redis (TLS Cache)
1. Sign in to [Upstash](https://upstash.com) and create a **Redis** database in the same region as your Render service (e.g., `us-east` or `eu-central`).
2. Copy the **TLS Redis URL** (starts with `rediss://`):
   ```text
   rediss://default:<password>@<endpoint>.upstash.io:6379
   ```
   > **Note:** `config/settings.py` automatically detects `rediss://` and configures TLS + `IGNORE_EXCEPTIONS=True` so transient cache hiccups never break storefront requests.

---

## 3. Provision Cloudinary (Persistent Product & Vendor Images)
1. Sign in to [Cloudinary](https://cloudinary.com) (free tier: 25 credits/month).
2. From the **Dashboard**, copy:
   - `Cloud Name` → `CLOUDINARY_CLOUD_NAME`
   - `API Key` → `CLOUDINARY_API_KEY`
   - `API Secret` → `CLOUDINARY_API_SECRET`
3. When these three variables are set, `config/settings.py` automatically routes all `ImageField` uploads (`products/`, `categories/`, `vendor_logos/`, `vendor_banners/`) to Cloudinary over HTTPS.

---

## 4. Deploy to Render via Blueprint (`render.yaml`)
1. Push your repository to GitHub (verify `.env` is **not** tracked: `git status`).
2. In the [Render Dashboard](https://dashboard.render.com), click **New + → Blueprint** and select your ShopSense repository.
3. Render detects `render.yaml` and creates two free Docker web services:
   - **`shopsense-web`** (Django + Gunicorn + WhiteNoise)
   - **`shopsense-api`** (FastAPI + Uvicorn)
4. Fill in the prompted environment variables (`sync: false`):
   - **Both services:**
     - `DATABASE_URL`: Neon PostgreSQL connection string (`?sslmode=require`)
     - `REDIS_URL`: Upstash `rediss://...` URL
     - `ALLOWED_HOSTS`: `shopsense-web.onrender.com,shopsense-api.onrender.com` (use your actual Render hostnames)
   - **`shopsense-api` only:**
     - `SECRET_KEY`: Use the same `SECRET_KEY` generated/set for `shopsense-web`
   - **`shopsense-web` only:**
     - `CSRF_TRUSTED_ORIGINS`: `https://shopsense-web.onrender.com`
     - `FASTAPI_PUBLIC_URL`: `https://shopsense-api.onrender.com`
     - `CLOUDINARY_CLOUD_NAME`, `CLOUDINARY_API_KEY`, `CLOUDINARY_API_SECRET`

---

## 5. Safe Migration & Staging Verification Checklist
After the first deploy completes:
1. **Health Checks:**
   - Visit `https://<your-web-service>.onrender.com/system-status` → expect HTTP `200`.
   - Visit `https://<your-api-service>.onrender.com/api/health` → expect HTTP `200` (`"status": "healthy"`).
2. **Static Files (WhiteNoise):**
   - Load `/` and verify CSS/JS assets (`shopsense-heritage-tokens.css`, `hero-3d.css`, `snowstorm.css`, `dark-mode.css`) return HTTP `200` with `DEBUG=False`.
3. **Media Uploads (Cloudinary):**
   - Log into the Admin/Vendor dashboard, upload a test product image, and confirm the rendered `<img>` `src` points to `https://res.cloudinary.com/...` and persists across a manual service restart.
4. **HTTPS & Security Headers:**
   - Confirm `http://` redirects to `https://`, login works (CSRF + `SESSION_COOKIE_SECURE=True`), and `X-Frame-Options: DENY` is present.
5. **Redis Cache (Upstash):**
   - In Render Shell for `shopsense-web`, verify cache connectivity:
     ```bash
     python manage.py shell -c "from django.core.cache import cache; cache.set('ping', 'ok', 30); print(cache.get('ping'))"
     ```
     Expect output: `ok`.
