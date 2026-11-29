"""
Milestone 4 Tests: Production Configuration, System Health, Executive KPI API,
and Analytics Data Quality Validation.
"""

from decimal import Decimal
import json

from django.test import Client
from fastapi.testclient import TestClient
import pytest

from analytics.validation import (
    check_customer_segmentation,
    check_forecast_accuracy,
    check_inventory_integrity,
    check_order_item_consistency,
    check_recommendation_coverage,
    check_revenue_consistency,
    run_all_validations,
)
from api.main import app as fastapi_app
from catalog.models import Category, Inventory, Product
from config.production_config import ProductionConfig, parse_database_url
from orders.models import Order, OrderItem
from vendors.models import VendorProfile


@pytest.fixture
def fastapi_client():
    return TestClient(fastapi_app)


class TestProductionConfig:
    """Tests for centralized ProductionConfig and database URL parsing."""

    def test_parse_postgres_url(self):
        cfg = parse_database_url("postgresql://shopuser:secret@db.internal:5432/shopsense_prod")
        assert cfg["ENGINE"] == "django.db.backends.postgresql"
        assert cfg["NAME"] == "shopsense_prod"
        assert cfg["USER"] == "shopuser"
        assert cfg["HOST"] == "db.internal"
        assert cfg["PORT"] == 5432

    def test_parse_sqlite_url(self):
        cfg = parse_database_url("sqlite:///test_local.sqlite3")
        assert cfg["ENGINE"] == "django.db.backends.sqlite3"
        assert cfg["NAME"] == "test_local.sqlite3"

    def test_production_validation_catches_insecure_defaults(self):
        config = ProductionConfig(
            environment="production",
            debug=True,
            secret_key="short-insecure-key",
            allowed_hosts=["*"],
            secure_ssl_redirect=False,
        )
        errors = config.validate()
        assert len(errors) == 4

    def test_production_validation_passes_secure_config(self):
        config = ProductionConfig(
            environment="production",
            debug=False,
            secret_key="a" * 64,
            allowed_hosts=["shopsense.example.com"],
            secure_ssl_redirect=True,
        )
        assert config.validate() == []


@pytest.mark.django_db
class TestSystemHealthEndpoint:
    """Tests for Django GET /system-status health check endpoint."""

    def test_system_status_returns_200_and_checks(self, client: Client):
        response = client.get("/system-status")
        assert response.status_code == 200
        payload = json.loads(response.content)
        assert payload["status"] == "healthy"
        assert "checks" in payload
        assert payload["checks"]["database"]["status"] == "healthy"
        assert "static_files" in payload["checks"]
        assert "disk_space" in payload["checks"]


@pytest.mark.django_db(transaction=True)
class TestExecutiveKPIAPI:
    """Tests for FastAPI GET /api/v1/analytics/executive/kpis."""

    def test_executive_kpis_requires_admin(self, fastapi_client, customer_user, vendor_user):
        resp_unauth = fastapi_client.get("/api/v1/analytics/executive/kpis")
        assert resp_unauth.status_code == 401

        resp_cust = fastapi_client.get(
            "/api/v1/analytics/executive/kpis",
            headers={"X-User-Email": customer_user.email},
        )
        assert resp_cust.status_code == 403

        resp_vendor = fastapi_client.get(
            "/api/v1/analytics/executive/kpis",
            headers={"X-User-Email": vendor_user.email},
        )
        assert resp_vendor.status_code == 403

    def test_executive_kpis_returns_metrics_for_admin(self, fastapi_client, admin_user, vendor_user, customer_user):
        vendor = VendorProfile.objects.create(
            user=vendor_user,
            vendor_id="VND90000001",
            business_name="Exec Test Vendor",
            contact_email=vendor_user.email,
            is_active=True,
        )
        cat = Category.objects.create(name="ExecCat", slug="execcat")
        prod = Product.objects.create(
            vendor=vendor,
            category=cat,
            name="Exec Watch",
            slug="exec-watch",
            description="Smartwatch",
            sku="EXEC-SKU-01",
            price=Decimal("4999.00"),
            status=Product.Status.ACTIVE,
        )
        Inventory.objects.create(product=prod, quantity=25, low_stock_threshold=5)

        order = Order.objects.create(
            user=customer_user,
            email=customer_user.email,
            status=Order.Status.DELIVERED,
            shipping_first_name="Test",
            shipping_last_name="Buyer",
            shipping_address="123 MG Road",
            shipping_city="Bengaluru",
            shipping_state="KA",
            shipping_postal_code="560001",
            subtotal=Decimal("4999.00"),
            total=Decimal("4999.00"),
        )
        OrderItem.objects.create(
            order=order,
            product=prod,
            vendor=vendor,
            product_name=prod.name,
            product_sku=prod.sku,
            quantity=1,
            unit_price=Decimal("4999.00"),
            total_price=Decimal("4999.00"),
        )

        resp = fastapi_client.get(
            "/api/v1/analytics/executive/kpis",
            headers={"X-User-Email": admin_user.email},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["currency"] == "INR"
        assert data["total_revenue"] >= 4999.0
        assert data["total_orders"] >= 1
        assert len(data["top_5_products"]) >= 1
        assert len(data["top_5_vendors"]) >= 1
        assert "inventory_health" in data
        assert "forecast_accuracy" in data


@pytest.mark.django_db
class TestAnalyticsValidation:
    """Tests for analytics/validation.py data quality checks."""

    def test_revenue_and_order_item_consistency_pass(self, vendor_user, customer_user):
        vendor = VendorProfile.objects.create(
            user=vendor_user,
            vendor_id="VND90000002",
            business_name="Val Vendor",
            contact_email=vendor_user.email,
            is_active=True,
        )
        prod = Product.objects.create(
            vendor=vendor,
            name="Val Product",
            slug="val-product",
            description="Validation item",
            sku="VAL-SKU-01",
            price=Decimal("1000.00"),
            status=Product.Status.ACTIVE,
        )
        order = Order.objects.create(
            user=customer_user,
            email=customer_user.email,
            status=Order.Status.CONFIRMED,
            shipping_first_name="Val",
            shipping_last_name="User",
            shipping_address="Road 1",
            shipping_city="Pune",
            shipping_state="MH",
            shipping_postal_code="411001",
            subtotal=Decimal("2000.00"),
            total=Decimal("2000.00"),
        )
        OrderItem.objects.create(
            order=order,
            product=prod,
            vendor=vendor,
            product_name=prod.name,
            product_sku=prod.sku,
            quantity=2,
            unit_price=Decimal("1000.00"),
            total_price=Decimal("2000.00"),
        )

        rev_res = check_revenue_consistency()
        assert rev_res["status"] == "PASS"

        ord_res = check_order_item_consistency()
        assert ord_res["status"] == "PASS"

        inv_res = check_inventory_integrity()
        assert inv_res["status"] == "PASS"

        summary = run_all_validations()
        assert summary["checks_count"] == 6
        assert summary["overall_status"] in ("PASS", "WARNING")


@pytest.mark.django_db
class TestRoleAwareCommandPalette:
    """Verify the 2027 role-aware Command Palette exposes only permitted actions per role."""

    def test_guest_sees_only_public_actions(self, client: Client):
        resp = client.get("/")
        assert resp.status_code == 200
        html = resp.content.decode("utf-8")
        assert "cmdk-backdrop" in html
        assert "Admin Command Center" not in html
        assert "Vendor Workspace" not in html

    def test_customer_does_not_see_admin_or_vendor_actions(self, customer_client: Client):
        resp = customer_client.get("/")
        assert resp.status_code == 200
        html = resp.content.decode("utf-8")
        assert "My Orders" in html
        assert "Admin Command Center" not in html
        assert "Vendor Workspace" not in html

    def test_vendor_sees_vendor_workspace_not_admin(self, vendor_client: Client, vendor_user):
        VendorProfile.objects.create(
            user=vendor_user,
            vendor_id="VND90000009",
            business_name="Palette Vendor",
            contact_email=vendor_user.email,
            is_active=True,
        )
        resp = vendor_client.get("/vendors/dashboard/")
        assert resp.status_code == 200
        html = resp.content.decode("utf-8")
        assert "Vendor Workspace" in html
        assert "Add New Product" in html
        assert "Admin Command Center" not in html

    def test_admin_sees_admin_command_center(self, authenticated_client: Client):
        resp = authenticated_client.get("/dashboard/")
        assert resp.status_code == 200
        html = resp.content.decode("utf-8")
        assert "Admin Command Center" in html
        assert "BI Executive Overview" in html
        assert "System Health Status" in html

    def test_login_page_has_guest_skip_and_autofill_button(self, client: Client):
        resp = client.get("/accounts/login/")
        assert resp.status_code == 200
        html = resp.content.decode("utf-8")
        assert "skipLoginGuestBtn" in html
        assert "guestAutofillBtn" in html
        assert "admin@shopsense.com" in html
        assert "demo.vendor.spices@shopsense.demo" in html
        assert "guest.demo@shopsense.demo" in html

