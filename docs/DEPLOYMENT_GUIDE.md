# ShopSense Deployment Guide

---

## 1. Prerequisites

- **Docker & Docker Compose** (recommended for containerized production)
- **PostgreSQL 16** (or managed Supabase PostgreSQL)
- **Python 3.14+** (for bare-metal deployment)
- **Redis 7** (optional, for analytics response caching)

---

## 2. Environment Configuration

Copy `.env.example` to `.env` and populate all production values:
```bash
cp .env.example .env
```
Critical production settings (validated by `config/production_config.py`):
- `ENVIRONMENT=production`
- `DEBUG=False`
- `SECRET_KEY=<50+ random characters>`
- `ALLOWED_HOSTS=yourdomain.com,www.yourdomain.com`
- `DB_ENGINE=django.db.backends.postgresql`
- `SECURE_SSL_REDIRECT=True`, `SESSION_COOKIE_SECURE=True`, `CSRF_COOKIE_SECURE=True`

---

## 3. Docker Deployment

```bash
# Build and start all services (Django, FastAPI, PostgreSQL, Redis, Nginx)
docker compose up -d --build

# Run database migrations
docker compose exec web python manage.py migrate

# Collect static files
docker compose exec web python manage.py collectstatic --noinput

# Create superuser
docker compose exec web python manage.py createsuperuser
```

---

## 4. Process Architecture

| Service | Command | Port |
|---------|---------|------|
| **Django Web (Gunicorn)** | `gunicorn config.wsgi:application --bind 0.0.0.0:8000 --workers 4` | `8000` |
| **FastAPI Analytics (Uvicorn)** | `uvicorn api.main:app --host 0.0.0.0 --port 8001 --workers 2` | `8001` |
| **PostgreSQL** | Managed / `postgres:16-alpine` | `5432` |
| **Nginx** | Reverse proxy with TLS termination & static/media serving | `80` / `443` |

---

## 5. Health Checks & Monitoring

- **Django Health Endpoint:** `GET /system-status` returns HTTP `200` when database, static files, disk, and cache are healthy, or `503` if degraded.
- **FastAPI Health Endpoint:** `GET /api/health` returns HTTP `200`.
- **Logs:** Production structured JSON logs are written to `logs/shopsense_prod.log` and `logs/shopsense.log`.
