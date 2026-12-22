"""
ShopSense FastAPI Analytics Application.
Provides authoritative, low-latency analytical endpoints across 6 domains:
1. Vendor Analytics
2. Demand Forecasting
3. Customer Intelligence
4. Product Recommendations
5. Advanced Revenue Analytics
6. Marketplace Benchmarking
"""

import os
import time
import django
from fastapi import FastAPI, HTTPException, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel

# Ensure Django is initialized when running standalone via Uvicorn
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')
try:
    django.setup()
except RuntimeError:
    pass

from django.conf import settings
from django.contrib.auth import authenticate
from django.db import connection

from api.auth import create_api_token
from api.security import (
    build_django_auth_request,
    clear_auth_failures,
    check_rate_limit,
    extract_client_ip,
    record_auth_failure,
)

from api.routers import (
    vendor,
    forecast,
    customers,
    recommendations,
    revenue,
    benchmarking,
    executive,
)

app = FastAPI(
    title="ShopSense Analytics API",
    description="Production-grade analytical APIs powering the ShopSense E-Commerce Marketplace BI Platform.",
    version="3.0.0",
    docs_url="/docs",
    redoc_url="/redoc",
)

# CORS middleware: never combine wildcard origins with credentials
_raw_origins = getattr(settings, "FASTAPI_CORS_ORIGINS", ["http://localhost:8000", "http://127.0.0.1:8000"])
_allowed_origins = [o.strip() for o in _raw_origins if o and o.strip() != "*"]

app.add_middleware(
    CORSMiddleware,
    allow_origins=_allowed_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "X-API-Key"],
)


@app.middleware("http")
async def add_process_time_header(request: Request, call_next):
    """Monitor request execution time for Locust & latency verification."""
    start_time = time.perf_counter()
    response = await call_next(request)
    process_time = (time.perf_counter() - start_time) * 1000  # in ms
    response.headers["X-Process-Time-Ms"] = f"{process_time:.2f}"
    return response


# Register Analytical API Routers under /api/v1/analytics and /api/analytics
for prefix in ("/api/v1/analytics", "/api/analytics"):
    app.include_router(vendor.router, prefix=prefix)
    app.include_router(forecast.router, prefix=prefix)
    app.include_router(customers.router, prefix=prefix)
    app.include_router(recommendations.router, prefix=prefix)
    app.include_router(revenue.router, prefix=prefix)
    app.include_router(benchmarking.router, prefix=prefix)
    app.include_router(executive.router, prefix=prefix)


class TokenRequest(BaseModel):
    email: str
    password: str


for _auth_prefix in ("/api/v1/auth", "/api/auth"):
    @app.post(f"{_auth_prefix}/token", tags=["Authentication"])
    def issue_token(request: Request, credentials: TokenRequest):
        """Authenticate using Django credentials (with Axes & rate limiting) and issue a signed Bearer token."""
        email = (credentials.email or "").strip()
        password = credentials.password or ""
        if not email or not password:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Email and password are required.",
            )

        client_ip = extract_client_ip(request)
        is_limited, retry_after = check_rate_limit(client_ip)
        if is_limited:
            return JSONResponse(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                content={"detail": "Too many failed authentication attempts. Please retry later."},
                headers={"Retry-After": str(retry_after)},
            )

        django_req = build_django_auth_request(request, client_ip)
        user = authenticate(request=django_req, username=email, password=password)
        if not user or not user.is_active:
            record_auth_failure(client_ip)
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid email or password.",
                headers={"WWW-Authenticate": "Bearer"},
            )

        clear_auth_failures(client_ip)
        ttl = int(getattr(settings, "API_TOKEN_TTL_SECONDS", 3600))
        return {
            "access_token": create_api_token(user, expires_in=ttl),
            "token_type": "bearer",
            "expires_in": ttl,
        }


@app.get("/api/health", tags=["Health"])
def health_check():
    """Service health check endpoint verifying live database connectivity."""
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
            cursor.fetchone()
    except Exception:
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content={
                "status": "unhealthy",
                "service": "ShopSense FastAPI Analytics Engine",
                "version": "3.0.0",
                "checks": {"database": "unavailable"},
            },
        )

    return {
        "status": "healthy",
        "service": "ShopSense FastAPI Analytics Engine",
        "version": "3.0.0",
        "checks": {"database": "connected"},
    }
