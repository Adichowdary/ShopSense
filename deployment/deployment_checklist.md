# ShopSense Pre-Deployment Checklist

## 1. Environment & Secrets
- [ ] `ENVIRONMENT=production` and `DEBUG=False`
- [ ] `SECRET_KEY` is at least 50 characters and cryptographically random
- [ ] `ALLOWED_HOSTS` explicitly lists production domains (no `*`)
- [ ] `.env` is excluded from version control (`.gitignore` / `.dockerignore`)
- [ ] `ProductionConfig().validate()` returns `0` errors

## 2. Database & Migrations
- [ ] PostgreSQL 16 instance provisioned and reachable
- [ ] `python manage.py migrate` applied cleanly
- [ ] Automated daily database backups configured and tested

## 3. Static & Media Assets
- [ ] `python manage.py collectstatic --noinput` completed
- [ ] Media storage volume/bucket mounted and writable

## 4. Security Hardening
- [ ] `SECURE_SSL_REDIRECT=True`
- [ ] `SESSION_COOKIE_SECURE=True` and `CSRF_COOKIE_SECURE=True`
- [ ] `SECURE_HSTS_SECONDS=31536000`
- [ ] SSL/TLS certificates installed on Nginx/load balancer
- [ ] Domain DNS records (A/CNAME) configured

## 5. Health & Monitoring
- [ ] `GET /system-status` returns HTTP `200` (`status: "healthy"`)
- [ ] `GET /api/health` returns HTTP `200`
- [ ] Structured logs (`logs/shopsense_prod.log`) monitored
