"""
Comprehensive tests for FastAPI /api/v1/auth/token security fix:
- Django HttpRequest bridge for AxesStandaloneBackend compatibility
- Trusted proxy IP extraction (anti-XFF-spoofing)
- Shared cache + fallback rate limiting (5 failures / 60s -> HTTP 429)
- Token signature, expiry, and role-based access enforcement
"""

import time
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import override_settings
from fastapi.testclient import TestClient

from api.auth import create_api_token, verify_api_token
from api.main import app
from api.security import (
    RATE_LIMIT_MAX_FAILURES,
    extract_client_ip,
    reset_fallback_rate_limiter,
)

User = get_user_model()


@pytest.fixture(autouse=True)
def _clean_rate_limit_state():
    cache.clear()
    reset_fallback_rate_limiter()
    yield
    cache.clear()
    reset_fallback_rate_limiter()


@pytest.fixture
def auth_users(transactional_db):
    admin = User.objects.create_user(
        email="api.admin@shopsense.test",
        password="StrongPassword123!",
        first_name="Api",
        last_name="Admin",
        role="ADMIN",
        is_staff=True,
        is_superuser=True,
    )
    customer = User.objects.create_user(
        email="api.customer@shopsense.test",
        password="StrongPassword123!",
        first_name="Api",
        last_name="Customer",
        role="CUSTOMER",
    )
    inactive = User.objects.create_user(
        email="api.inactive@shopsense.test",
        password="StrongPassword123!",
        first_name="Api",
        last_name="Inactive",
        role="CUSTOMER",
        is_active=False,
    )
    return {"admin": admin, "customer": customer, "inactive": inactive}


class TestFastAPIAuthSecurity:
    def test_valid_credentials_issue_signed_token(self, auth_users):
        client = TestClient(app)
        resp = client.post(
            "/api/v1/auth/token",
            json={"email": "api.admin@shopsense.test", "password": "StrongPassword123!"},
        )
        assert resp.status_code == 200
        body = resp.json()
        assert body["token_type"] == "bearer"
        assert body["expires_in"] > 0
        payload = verify_api_token(body["access_token"])
        assert payload["email"] == "api.admin@shopsense.test"

    def test_invalid_credentials_and_nonexistent_user_are_uniform(self, auth_users):
        client = TestClient(app)
        r_wrong = client.post(
            "/api/v1/auth/token",
            json={"email": "api.admin@shopsense.test", "password": "WrongPassword!"},
        )
        r_missing = client.post(
            "/api/v1/auth/token",
            json={"email": "nobody@shopsense.test", "password": "WrongPassword!"},
        )
        assert r_wrong.status_code == 401
        assert r_missing.status_code == 401
        assert r_wrong.json()["detail"] == r_missing.json()["detail"]

    def test_missing_credentials_rejected(self, auth_users):
        client = TestClient(app)
        r_empty = client.post("/api/v1/auth/token", json={"email": "  ", "password": ""})
        assert r_empty.status_code == 400
        r_missing_field = client.post("/api/v1/auth/token", json={"email": "api.admin@shopsense.test"})
        assert r_missing_field.status_code == 422

    def test_inactive_user_rejected(self, auth_users):
        client = TestClient(app)
        resp = client.post(
            "/api/v1/auth/token",
            json={"email": "api.inactive@shopsense.test", "password": "StrongPassword123!"},
        )
        assert resp.status_code == 401

    @override_settings(AXES_ENABLED=True)
    def test_axes_enabled_authentication_succeeds_without_request_error(self, auth_users):
        client = TestClient(app)
        resp = client.post(
            "/api/v1/auth/token",
            json={"email": "api.admin@shopsense.test", "password": "StrongPassword123!"},
        )
        assert resp.status_code == 200
        assert "access_token" in resp.json()

    def test_trusted_proxy_ip_extraction_prevents_xff_spoofing(self):
        fake_req_trusted = SimpleNamespace(
            client=SimpleNamespace(host="10.0.0.5"),
            headers={"x-forwarded-for": "1.2.3.4, 198.51.100.42"},
        )
        with override_settings(AXES_IPWARE_PROXY_COUNT=1):
            assert extract_client_ip(fake_req_trusted) == "198.51.100.42"

        fake_req_untrusted = SimpleNamespace(
            client=SimpleNamespace(host="8.8.8.8"),
            headers={"x-forwarded-for": "1.2.3.4"},
        )
        assert extract_client_ip(fake_req_untrusted) == "8.8.8.8"

    def test_five_failed_attempts_trigger_429_and_spoofed_xff_cannot_bypass(self, auth_users):
        client = TestClient(app)
        for i in range(RATE_LIMIT_MAX_FAILURES):
            r = client.post(
                "/api/v1/auth/token",
                json={"email": "api.admin@shopsense.test", "password": "WrongPassword!"},
                headers={"X-Forwarded-For": f"1.2.3.{i + 1}, 198.51.100.77"},
            )
            assert r.status_code == 401

        r_blocked = client.post(
            "/api/v1/auth/token",
            json={"email": "api.admin@shopsense.test", "password": "StrongPassword123!"},
            headers={"X-Forwarded-For": "9.9.9.9, 198.51.100.77"},
        )
        assert r_blocked.status_code == 429
        assert int(r_blocked.headers["Retry-After"]) >= 1

    def test_rate_limit_expires_after_window(self, auth_users):
        client = TestClient(app)
        # Force fallback path with mocked monotonic clock across threads
        now = [1000.0]
        with patch("django.core.cache.backends.locmem.LocMemCache.get", side_effect=RuntimeError("redis down")), patch(
            "django.core.cache.backends.locmem.LocMemCache.add", side_effect=RuntimeError("redis down")
        ), patch("api.security.time.monotonic", side_effect=lambda: now[0]):
            for _ in range(RATE_LIMIT_MAX_FAILURES):
                r = client.post(
                    "/api/v1/auth/token",
                    json={"email": "api.admin@shopsense.test", "password": "Wrong!"},
                )
                assert r.status_code == 401

            r_429 = client.post(
                "/api/v1/auth/token",
                json={"email": "api.admin@shopsense.test", "password": "StrongPassword123!"},
            )
            assert r_429.status_code == 429

            now[0] += 61.0
            r_ok = client.post(
                "/api/v1/auth/token",
                json={"email": "api.admin@shopsense.test", "password": "StrongPassword123!"},
            )
            assert r_ok.status_code == 200

    def test_redis_unavailable_fallback_still_rate_limits(self, auth_users):
        client = TestClient(app)
        with patch("api.security.cache.get", return_value=None), patch(
            "api.security.cache.add", return_value=False
        ):
            for _ in range(RATE_LIMIT_MAX_FAILURES):
                r = client.post(
                    "/api/v1/auth/token",
                    json={"email": "api.admin@shopsense.test", "password": "Wrong!"},
                )
                assert r.status_code == 401
            r_429 = client.post(
                "/api/v1/auth/token",
                json={"email": "api.admin@shopsense.test", "password": "StrongPassword123!"},
            )
            assert r_429.status_code == 429

    def test_role_enforcement_and_token_tamper_expiry(self, auth_users):
        client = TestClient(app)
        r_cust = client.post(
            "/api/v1/auth/token",
            json={"email": "api.customer@shopsense.test", "password": "StrongPassword123!"},
        )
        assert r_cust.status_code == 200
        cust_tok = r_cust.json()["access_token"]

        # Customer token cannot access admin executive endpoint
        r_exec = client.get(
            "/api/v1/analytics/executive/kpis",
            headers={"Authorization": f"Bearer {cust_tok}"},
        )
        assert r_exec.status_code == 403

        # Tampered token rejected
        with pytest.raises(Exception):
            verify_api_token(cust_tok[:-4] + "XXXX")

        # Expired token rejected
        expired_tok = create_api_token(auth_users["admin"], expires_in=-10)
        with pytest.raises(Exception):
            verify_api_token(expired_tok)
