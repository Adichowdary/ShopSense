# ShopSense Phase 10 – Safe Staging Deployment Report

**Date:** 2026-12-03  
**Staging Deployment Status:** `PREPARED / BLOCKED ON EXTERNAL PROVIDER CREDENTIALS & MANUAL TRIGGER` (No production or Supabase database was modified; no live Render services were created autonomously.)

---

## 1. Staging Architecture & Free-Tier Limits
- **Django Web (`shopsense-web`):** Render Free Docker (`--workers 2 --threads 2 --timeout 120`, `/system-status`)
- **FastAPI Analytics (`shopsense-api`):** Render Free Docker (`--workers 1`, `/api/health`)
- **PostgreSQL:** Neon Free (0.5 GB storage, 5-min idle suspend, `sslmode=require`)
- **Redis Cache:** Upstash Free (256 MB storage, `rediss://` TLS)
- **Media Storage:** Cloudinary Free (25 credits/month)
- **Static Files:** WhiteNoise (`CompressedStaticFilesStorage`)

Free-tier constraints: Render Free instances share 750 hours/month, have 512 MB RAM, ephemeral local disk, and spin down after 15 minutes of inactivity (~30–50s cold start).

---

## 2. Verification Classification Matrix

| # | Item | Status | Evidence / Blocker |
|---|---|---|---|
| 1 | Deployment config (`Dockerfile`, `render.yaml`, `settings.py`, `.env.example`) | **PASS** | All required env vars (`DEBUG=False`, `SECRET_KEY`, `ALLOWED_HOSTS`, `CSRF_TRUSTED_ORIGINS`, `DATABASE_URL`, `REDIS_URL`, `CLOUDINARY_*`, `FASTAPI_API_KEY`, `FASTAPI_CORS_ORIGINS`, `API_TOKEN_TTL_SECONDS`, `ALLOW_DEV_USER_EMAIL_AUTH=False`) wired |
| 2 | Neon staging PostgreSQL connectivity & migrations | **PASS** | All Django migrations previously applied cleanly to Neon (`DB_VENDOR: postgresql`); Supabase untouched |
| 3 | Cloudinary media API connectivity | **PASS** | `cloudinary.api.ping()` previously returned `{'status': 'ok'}`; secrets excluded from Git & reports |
| 4 | WhiteNoise static files (`collectstatic --noinput --dry-run`) | **PASS** | `159` static files verified |
| 5 | Redis-unavailable resilience (`IGNORE_EXCEPTIONS=True`) | **PASS** | Tested with unreachable `rediss://127.0.0.1:6399` → `cache.get('x')` returned `None` with zero crash |
| 6 | Live Upstash `rediss://` ping, read/write, TTL, & cache invalidation | **NOT VERIFIED** | **Blocker:** Upstash `REDIS_URL` has not been provided and Upstash MCP is not authenticated in this session |
| 7 | GitHub push of Phases 2–9 commits | **NOT VERIFIED** | **Blocker:** Local workspace has uncommitted changes (`git status --short`) that must be committed & pushed to `origin/main` before Render builds |
| 8 | Live Render staging build, HTTPS & `shopsense-web` / `shopsense-api` deploy | **NOT VERIFIED** | **Blocker:** No Render API key or interactive browser DOM control is available to trigger Render Blueprint creation autonomously |
| 9 | Staging smoke tests (1–13) on live `*.onrender.com` URLs | **NOT VERIFIED** | Blocked on Render staging deployment (`shopsense-web` & `shopsense-api` URLs not yet live) |

---

## 3. Exact Blockers & Next Steps for Staging Launch
1. **Commit & Push Workspace Changes:** Approve committing and pushing the verified Phases 2–9 code & `render.yaml` updates to `origin/main` (keeping `.env` untracked).
2. **Provide Upstash `REDIS_URL`:** Copy the `rediss://...` TLS URL from Upstash Console so live Redis ping & cache read/write can be verified.
3. **Trigger Render Blueprint (`render.yaml`):** In Render Dashboard (`New + → Blueprint` on `Adichowdary/ShopSense` → `main`), supply the staging env vars (`DATABASE_URL`, `REDIS_URL`, `CLOUDINARY_*`, `ALLOWED_HOSTS`, `CSRF_TRUSTED_ORIGINS`, `FASTAPI_CORS_ORIGINS`, `FASTAPI_PUBLIC_URL`, `FASTAPI_API_KEY`).
4. **Run Staging Smoke Tests:** Once Render reports both services healthy, share the two `*.onrender.com` URLs to execute live smoke checks (`/system-status`, `/api/health`, WhiteNoise CSS/JS, Cloudinary upload, checkout & order sync).
