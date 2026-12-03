"""
Phase 2 Security & Bug Regression Tests for ShopSense.
Verifies FastAPI signed-token authentication, API key isolation, CORS origins,
real DB health check, catalog low-stock F() filter, and non-fabricated forecast accuracy.
"""

from decimal import Decimal
from unittest.mock import patch

import pytest
from django.urls import reverse
from fastapi.testclient import TestClient

from accounts.models import User
from api.auth import create_api_token
from api.main import app
from catalog.models import Category, Inventory, Product
from vendors.models import VendorProfile

pytestmark = pytest.mark.django_db(transaction=True)


@pytest.fixture
def api_client():
    return TestClient(app)


@pytest.fixture
def security_actors(db):
    admin = User.objects.create_user(
        email="sec_admin@example.com",
        password="StrongPassword123!",
        role=User.Role.ADMIN,
        is_staff=True,
    )
    customer = User.objects.create_user(
        email="sec_customer@example.com",
        password="StrongPassword123!",
        role=User.Role.CUSTOMER,
    )
    vendor_user_a = User.objects.create_user(
        email="sec_vendor_a@example.com",
        password="StrongPassword123!",
        role=User.Role.VENDOR,
    )
    vendor_a = VendorProfile.objects.create(
        user=vendor_user_a,
        vendor_id="VNDSEC001",
        business_name="Vendor A",
        contact_email=vendor_user_a.email,
        is_active=True,
    )
    vendor_user_b = User.objects.create_user(
        email="sec_vendor_b@example.com",
        password="StrongPassword123!",
        role=User.Role.VENDOR,
    )
    vendor_b = VendorProfile.objects.create(
        user=vendor_user_b,
        vendor_id="VNDSEC002",
        business_name="Vendor B",
        contact_email=vendor_user_b.email,
        is_active=True,
    )
    return {
        "admin": admin,
        "customer": customer,
        "vendor_user_a": vendor_user_a,
        "vendor_a": vendor_a,
        "vendor_user_b": vendor_user_b,
        "vendor_b": vendor_b,
    }


class TestFastAPISecurity:
    def test_missing_auth_returns_401(self, api_client):
        resp = api_client.get("/api/v1/analytics/executive/kpis")
        assert resp.status_code == 401

    def test_raw_email_or_pk_bearer_rejected(self, api_client, security_actors):
        admin = security_actors["admin"]
        resp_email = api_client.get(
            "/api/v1/analytics/executive/kpis",
            headers={"Authorization": f"Bearer {admin.email}"},
        )
        assert resp_email.status_code == 401

        resp_pk = api_client.get(
            "/api/v1/analytics/executive/kpis",
            headers={"Authorization": f"Bearer {admin.pk}"},
        )
        assert resp_pk.status_code == 401

    def test_tampered_token_rejected(self, api_client, security_actors):
        token = create_api_token(security_actors["admin"])
        tampered = token[:-4] + "XXXX"
        resp = api_client.get(
            "/api/v1/analytics/executive/kpis",
            headers={"Authorization": f"Bearer {tampered}"},
        )
        assert resp.status_code == 401

    def test_expired_token_rejected(self, api_client, security_actors):
        expired = create_api_token(security_actors["admin"], expires_in=-10)
        resp = api_client.get(
            "/api/v1/analytics/executive/kpis",
            headers={"Authorization": f"Bearer {expired}"},
        )
        assert resp.status_code == 401

    def test_disabled_user_rejected(self, api_client, security_actors):
        admin = security_actors["admin"]
        token = create_api_token(admin)
        admin.is_active = False
        admin.save(update_fields=["is_active"])

        resp = api_client.get(
            "/api/v1/analytics/executive/kpis",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert resp.status_code == 401

    def test_dev_email_header_blocked_when_disabled(self, api_client, security_actors, settings):
        settings.ALLOW_DEV_USER_EMAIL_AUTH = False
        resp = api_client.get(
            "/api/v1/analytics/executive/kpis",
            headers={"X-User-Email": security_actors["admin"].email},
        )
        assert resp.status_code == 401

    def test_token_endpoint_and_admin_access(self, api_client, security_actors):
        bad_login = api_client.post(
            "/api/v1/auth/token",
            json={"email": security_actors["admin"].email, "password": "WrongPassword!"},
        )
        assert bad_login.status_code == 401

        good_login = api_client.post(
            "/api/v1/auth/token",
            json={"email": security_actors["admin"].email, "password": "StrongPassword123!"},
        )
        assert good_login.status_code == 200
        token = good_login.json()["access_token"]

        resp = api_client.get(
            "/api/v1/analytics/executive/kpis",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert resp.status_code == 200

    def test_role_enforcement_and_vendor_isolation(self, api_client, security_actors):
        cust_token = create_api_token(security_actors["customer"])
        vendor_a_token = create_api_token(security_actors["vendor_user_a"])
        vendor_b = security_actors["vendor_b"]

        # Customer cannot access admin or vendor endpoints
        assert api_client.get(
            "/api/v1/analytics/executive/kpis",
            headers={"Authorization": f"Bearer {cust_token}"},
        ).status_code == 403
        assert api_client.get(
            "/api/v1/analytics/vendor/summary",
            headers={"Authorization": f"Bearer {cust_token}"},
        ).status_code == 403

        # Vendor A cannot access admin endpoint
        assert api_client.get(
            "/api/v1/analytics/executive/kpis",
            headers={"Authorization": f"Bearer {vendor_a_token}"},
        ).status_code == 403

        # Vendor A cannot query Vendor B's private metrics
        cross_vendor = api_client.get(
            f"/api/v1/analytics/vendor/summary?vendor_id={vendor_b.id}",
            headers={"Authorization": f"Bearer {vendor_a_token}"},
        )
        assert cross_vendor.status_code == 403

        # Vendor A can access their own metrics
        own_vendor = api_client.get(
            "/api/v1/analytics/vendor/summary",
            headers={"Authorization": f"Bearer {vendor_a_token}"},
        )
        assert own_vendor.status_code == 200

    def test_api_key_rejects_secret_key_and_invalid_key(self, api_client, security_actors, settings):
        settings.FASTAPI_API_KEY = "dedicated-prod-api-key"

        # Using Django SECRET_KEY as X-API-Key must fail
        resp_secret = api_client.get(
            "/api/v1/analytics/executive/kpis",
            headers={"X-API-Key": settings.SECRET_KEY},
        )
        assert resp_secret.status_code == 401

        resp_invalid = api_client.get(
            "/api/v1/analytics/executive/kpis",
            headers={"X-API-Key": "wrong-key"},
        )
        assert resp_invalid.status_code == 401

        resp_valid = api_client.get(
            "/api/v1/analytics/executive/kpis",
            headers={"X-API-Key": "dedicated-prod-api-key"},
        )
        assert resp_valid.status_code == 200

    def test_cors_allows_configured_and_blocks_disallowed(self, api_client):
        allowed_preflight = api_client.options(
            "/api/health",
            headers={
                "Origin": "http://localhost:8000",
                "Access-Control-Request-Method": "GET",
            },
        )
        assert allowed_preflight.headers.get("access-control-allow-origin") == "http://localhost:8000"

        blocked_preflight = api_client.options(
            "/api/health",
            headers={
                "Origin": "https://evil.example.com",
                "Access-Control-Request-Method": "GET",
            },
        )
        assert "access-control-allow-origin" not in blocked_preflight.headers

    def test_health_check_success_and_db_failure(self, api_client):
        ok_resp = api_client.get("/api/health")
        assert ok_resp.status_code == 200
        assert ok_resp.json()["status"] == "healthy"
        assert ok_resp.json()["checks"]["database"] == "connected"

        with patch("api.main.connection") as mock_conn:
            mock_conn.cursor.side_effect = RuntimeError("password=secret db down")
            fail_resp = api_client.get("/api/health")
        assert fail_resp.status_code == 503
        body = fail_resp.json()
        assert body["status"] == "unhealthy"
        assert body["checks"]["database"] == "unavailable"
        assert "secret" not in fail_resp.text


class TestBugFixesAndMetrics:
    def test_executive_forecast_accuracy_unavailable_without_model(self, api_client, security_actors):
        token = create_api_token(security_actors["admin"])
        resp = api_client.get(
            "/api/v1/analytics/executive/kpis",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert resp.status_code == 200
        fa = resp.json()["forecast_accuracy"]
        assert fa["accuracy_percent"] is None
        assert fa["status"] == "unavailable"

    def test_catalog_stock_filters_low_in_and_out_of_stock(self, client, security_actors):
        admin = security_actors["admin"]
        vendor = security_actors["vendor_a"]
        cat = Category.objects.create(name="StockFilterCat", slug="stockfiltercat")

        p_in = Product.objects.create(
            vendor=vendor, category=cat, name="Healthy Stock Item", slug="healthy-item",
            description="desc", sku="STK-IN-1", price=Decimal("100.00"), status=Product.Status.ACTIVE,
        )
        Inventory.objects.create(product=p_in, quantity=50, low_stock_threshold=5)

        p_low = Product.objects.create(
            vendor=vendor, category=cat, name="Low Stock Item", slug="low-item",
            description="desc", sku="STK-LOW-1", price=Decimal("100.00"), status=Product.Status.ACTIVE,
        )
        Inventory.objects.create(product=p_low, quantity=3, low_stock_threshold=5)

        p_out = Product.objects.create(
            vendor=vendor, category=cat, name="Out Stock Item", slug="out-item",
            description="desc", sku="STK-OUT-1", price=Decimal("100.00"), status=Product.Status.ACTIVE,
        )
        Inventory.objects.create(product=p_out, quantity=0, low_stock_threshold=5)

        client.force_login(admin)
        url = reverse("catalog:product_list")

        low_resp = client.get(url, {"stock": "low_stock"})
        assert low_resp.status_code == 200
        assert "Low Stock Item" in low_resp.content.decode()
        assert "Healthy Stock Item" not in low_resp.content.decode()

        in_resp = client.get(url, {"stock": "in_stock"})
        assert in_resp.status_code == 200
        assert "Healthy Stock Item" in in_resp.content.decode()
        assert "Out Stock Item" not in in_resp.content.decode()

        out_resp = client.get(url, {"stock": "out_of_stock"})
        assert out_resp.status_code == 200
        assert "Out Stock Item" in out_resp.content.decode()
        assert "Healthy Stock Item" not in out_resp.content.decode()
