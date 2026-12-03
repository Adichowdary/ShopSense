# ShopSense Phase 7 – Free-Tier Deployment Readiness Report

**Status:** `READY FOR MANUAL DEPLOYMENT` (No automatic deployment performed; production/Supabase DB untouched)

---

## 1. Target Free-Tier Architecture & Verified Provider Limitations

| Component | Provider | Free-Tier Limits & Operational Constraints |
|---|---|---|
| **Django Web (`shopsense-web`)** | Render (Free Docker) | 512 MB RAM, 0.1–0.5 vCPU, 750 free hours/month shared across account; spins down after 15 min idle (~30–50s cold start); ephemeral filesystem |
| **FastAPI Analytics (`shopsense-api`)** | Render (Free Docker) | Shares the 750 free hours/month pool & 512 MB RAM limit (`--workers 1` configured); spins down after 15 min idle |
| **PostgreSQL** | Neon (Free) | 0.5 GB storage, auto-suspends compute after 5 min idle (~1–2s wake), TLS required (`sslmode=require`) |
| **Redis Cache** | Upstash (Free) | 256 MB storage, monthly/daily command caps, TLS required (`rediss://...`) |
| **Media Storage** | Cloudinary (Free) | 25 credits/month (~25 GB storage/bandwidth/transformations) |
| **Static Files** | WhiteNoise | Bundled in Django (`CompressedStaticFilesStorage`), zero external cost |

**Estimated Cost:** `$0/month` within free-tier quotas. Exceeding 750 combined web-service hours/month or upgrading to always-on Starter instances on Render costs `$7/month` per service.

---

## 2. Configuration, Security & Readiness Checklist

| Check | Status | Evidence / Notes |
|---|---|---|
| Production `DEBUG=False`, `SECRET_KEY`, `ALLOWED_HOSTS`, `CSRF_TRUSTED_ORIGINS` | **PASS** | Configured in `config/settings.py`, `.env.example`, and `render.yaml` |
| HTTPS, HSTS, Secure Cookies (`SECURE_PROXY_SSL_HEADER`, `SSL_REDIRECT`, `SECURE_HSTS_*`) | **PASS** | `manage.py check --deploy` passed (`W005`/`W021` cleared when `SECURE_HSTS_INCLUDE_SUBDOMAINS=True` & `SECURE_HSTS_PRELOAD=True` in `render.yaml`) |
| FastAPI CORS & Auth Hardening | **PASS** | `FASTAPI_CORS_ORIGINS` env-controlled (no wildcard+credentials); HMAC-SHA256 signed tokens; `ALLOW_DEV_USER_EMAIL_AUTH=False` in `render.yaml` |
| Dedicated FastAPI API Key | **PASS** | `FASTAPI_API_KEY` added to `render.yaml` & `.env.example` (never uses Django `SECRET_KEY`) |
| Pending Migrations (`makemigrations --check --dry-run`) | **PASS** | `No changes detected` |
| Static Files (`collectstatic --noinput --dry-run` + WhiteNoise) | **PASS** | `159 static files` collected cleanly; `CompressedStaticFilesStorage` configured |
| Cloudinary Credentials & Connectivity | **PASS** | `cloudinary.api.ping()` returned `{'status': 'ok'}` earlier in session; not committed to Git |
| Neon PostgreSQL Migrations | **PASS** | All migrations previously applied cleanly to Neon (`DB_VENDOR: postgresql`) |
| KPI Cache Invalidation & Redis Fallback | **PASS** | `invalidate_kpis_cache()` wired on checkout/status change; `IGNORE_EXCEPTIONS=True` + `LocMemCache` fallback |
| FastAPI `/api/health` & Django `/system-status` DB Probes | **PASS** | Both execute `SELECT 1` and return HTTP `503` on DB failure |
| Local Docker Image Build (`docker build`) | **NOT VERIFIED** | `docker` CLI is not installed on this Windows host (will be built by Render's Docker builder) |
| Upstash `rediss://` Live Ping | **NOT VERIFIED** | Awaiting user's `REDIS_URL` from Upstash Console |
| Multi-Client PostgreSQL `select_for_update()` Concurrency | **NOT VERIFIED** | SQLite tests pass (`349 passed`), but isolated PostgreSQL multi-connection stress test has not been run yet |
| Live Render Staging Deployment | **NOT VERIFIED** | Intentionally not deployed automatically |

---

## 3. PostgreSQL Concurrency Verification Plan (Isolated Temporary DB)
Run against a **temporary PostgreSQL test database** (`test_shopsense_conc`, never production) using two concurrent worker threads/processes:
1. Seed 1 active product with `Inventory.quantity = 3`.
2. Dispatch 5 concurrent `orders:place_order` requests each ordering `quantity = 1` (or 2 concurrent requests ordering `2` units each).
3. **Expected Result:** Exactly 3 units succeed (or 1 request of 2 units succeeds and the 2nd fails with insufficient stock), `Inventory.quantity` never becomes `< 0`, `Product.status` transitions to `OUT_OF_STOCK` at `0`, and failed transactions roll back cleanly with zero partial `Order`/`Payment` rows.
4. Cancel 1 order via `update_order_status(..., CANCELLED)` and verify `Inventory.quantity` increments and `Product.status` reactivates to `ACTIVE`.

---

## 4. Safe Migration, Backup & Rollback Procedure
- **Backup Before Schema Change (Read-Only):**
  ```bash
  pg_dump --no-owner --no-acl "$DATABASE_URL" > shopsense_pre_deploy.sql
  ```
- **Apply Migrations:** `Dockerfile` runs `python manage.py migrate --noinput` idempotently on container start (`render.yaml` Free plan compatible).
- **Rollback:** Revert to the previous Render deploy commit in Render Dashboard (`Rollback to this deploy`) and, if a schema rollback is required, restore `shopsense_pre_deploy.sql` into a new Neon branch (`neon branches`) rather than overwriting live data.

---

## 5. Modified Files in Phase 7 & Remaining Blockers
- **Modified:** [render.yaml](file:///c:/Users/adich/OneDrive/Desktop/infosys%20project/render.yaml) (added `ALLOW_DEV_USER_EMAIL_AUTH: "False"`, `FASTAPI_CORS_ORIGINS`, `FASTAPI_API_KEY`, `API_TOKEN_TTL_SECONDS`).
- **Added:** [reports/PHASE7_DEPLOYMENT_READINESS.md](file:///c:/Users/adich/OneDrive/Desktop/infosys%20project/reports/PHASE7_DEPLOYMENT_READINESS.md).
- **Blockers / Manual Steps Required Before Going Live:**
  1. Push latest commits (`Phases 2–7`) to `origin/main` (requires user approval).
  2. Supply `REDIS_URL` (`rediss://...` from Upstash), `ALLOWED_HOSTS`, `CSRF_TRUSTED_ORIGINS`, `FASTAPI_CORS_ORIGINS`, `FASTAPI_PUBLIC_URL`, and `FASTAPI_API_KEY` in Render Blueprint setup.
  3. Verify live staging `/system-status`, `/api/health`, WhiteNoise static assets, and Cloudinary uploads after Render deploy.
