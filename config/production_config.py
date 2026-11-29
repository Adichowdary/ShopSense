"""
Centralized Production Configuration for ShopSense Platform.
Provides environment-driven configuration, database URL parsing, secret validation,
security headers, analytics cache TTLs, ML artifact paths, and structured logging.
"""

from dataclasses import dataclass, field
import os
from pathlib import Path
from typing import Any, Dict, List
from urllib.parse import urlparse


BASE_DIR = Path(__file__).resolve().parent.parent


def parse_database_url(database_url: str) -> Dict[str, Any]:
    """Parse a standard PostgreSQL or SQLite DATABASE_URL into Django DATABASES format."""
    if not database_url:
        return {}

    parsed = urlparse(database_url)
    scheme = parsed.scheme.lower()

    if scheme in ("postgres", "postgresql", "pgsql"):
        return {
            "ENGINE": "django.db.backends.postgresql",
            "NAME": parsed.path.lstrip("/") or "shopsense",
            "USER": parsed.username or "postgres",
            "PASSWORD": parsed.password or "",
            "HOST": parsed.hostname or "localhost",
            "PORT": parsed.port or 5432,
            "CONN_MAX_AGE": int(os.environ.get("DB_CONN_MAX_AGE", "60")),
            "OPTIONS": {"connect_timeout": 10},
        }
    if scheme == "sqlite":
        db_path = parsed.path.lstrip("/") or str(BASE_DIR / "db.sqlite3")
        return {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": db_path,
        }

    raise ValueError(f"Unsupported database URL scheme: {scheme}")


@dataclass
class ProductionConfig:
    """Validated production configuration container for Django and FastAPI."""

    environment: str = field(default_factory=lambda: os.environ.get("ENVIRONMENT", "development"))
    debug: bool = field(default_factory=lambda: os.environ.get("DEBUG", "False").lower() == "true")
    secret_key: str = field(default_factory=lambda: os.environ.get("SECRET_KEY", ""))
    allowed_hosts: List[str] = field(
        default_factory=lambda: [
            h.strip()
            for h in os.environ.get("ALLOWED_HOSTS", "localhost,127.0.0.1").split(",")
            if h.strip()
        ]
    )
    database_url: str = field(default_factory=lambda: os.environ.get("DATABASE_URL", ""))

    # API & Rate Limiting
    api_version: str = "3.0.0"
    api_rate_limit_per_minute: int = field(
        default_factory=lambda: int(os.environ.get("API_RATE_LIMIT_PER_MINUTE", "120"))
    )
    cors_allowed_origins: List[str] = field(
        default_factory=lambda: [
            o.strip()
            for o in os.environ.get("CORS_ALLOWED_ORIGINS", "http://localhost:8000").split(",")
            if o.strip()
        ]
    )

    # Analytics & Caching
    analytics_cache_ttl_seconds: int = field(
        default_factory=lambda: int(os.environ.get("ANALYTICS_CACHE_TTL", "300"))
    )
    redis_url: str = field(default_factory=lambda: os.environ.get("REDIS_URL", "redis://localhost:6379/0"))

    # ML Model Artifact Paths
    ml_artifacts_dir: Path = field(
        default_factory=lambda: Path(os.environ.get("ML_ARTIFACTS_DIR", str(BASE_DIR / "mlruns")))
    )
    forecast_horizon_days: int = field(
        default_factory=lambda: int(os.environ.get("FORECAST_HORIZON_DAYS", "30"))
    )

    # Security Headers
    secure_ssl_redirect: bool = field(
        default_factory=lambda: os.environ.get("SECURE_SSL_REDIRECT", "True").lower() == "true"
    )
    session_cookie_secure: bool = field(
        default_factory=lambda: os.environ.get("SESSION_COOKIE_SECURE", "True").lower() == "true"
    )
    csrf_cookie_secure: bool = field(
        default_factory=lambda: os.environ.get("CSRF_COOKIE_SECURE", "True").lower() == "true"
    )
    secure_hsts_seconds: int = field(
        default_factory=lambda: int(os.environ.get("SECURE_HSTS_SECONDS", "31536000"))
    )

    # Health Check Thresholds
    health_min_disk_mb: int = 256
    health_max_memory_percent: float = 95.0

    def validate(self) -> List[str]:
        """Validate configuration for production readiness. Returns list of validation errors."""
        errors: List[str] = []
        is_prod = self.environment.lower() == "production"

        if is_prod:
            if self.debug:
                errors.append("DEBUG must be False in production.")
            if not self.secret_key or len(self.secret_key) < 50 or "insecure" in self.secret_key.lower():
                errors.append("SECRET_KEY must be at least 50 characters and not an insecure default in production.")
            if not self.allowed_hosts or self.allowed_hosts == ["*"]:
                errors.append("ALLOWED_HOSTS must specify explicit hostnames in production.")
            if not self.secure_ssl_redirect:
                errors.append("SECURE_SSL_REDIRECT should be True in production.")
        return errors

    def get_logging_config(self) -> Dict[str, Any]:
        """Return structured logging configuration dictionary."""
        log_dir = BASE_DIR / "logs"
        os.makedirs(log_dir, exist_ok=True)
        return {
            "version": 1,
            "disable_existing_loggers": False,
            "formatters": {
                "json_structured": {
                    "format": '{"timestamp": "%(asctime)s", "level": "%(levelname)s", "logger": "%(name)s", "module": "%(module)s", "message": "%(message)s"}',
                },
                "console": {
                    "format": "[%(levelname)s] %(asctime)s %(name)s: %(message)s",
                },
            },
            "handlers": {
                "console": {
                    "class": "logging.StreamHandler",
                    "formatter": "console",
                    "level": "INFO",
                },
                "production_file": {
                    "class": "logging.FileHandler",
                    "filename": str(log_dir / "shopsense_prod.log"),
                    "formatter": "json_structured",
                    "level": "INFO",
                },
            },
            "root": {
                "handlers": ["console", "production_file"],
                "level": "INFO",
            },
        }
