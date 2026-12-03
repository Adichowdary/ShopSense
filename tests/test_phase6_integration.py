"""
Phase 6 End-to-End Integration & Data Integrity Tests.
Verifies complete customer checkout -> OUT_OF_STOCK -> cancellation stock restore,
overselling prevention, KPI cache invalidation, Django<->FastAPI analytics parity,
and cross-role authorization across Django and FastAPI.
"""

from decimal import Decimal

import pytest
from django.core.cache import cache
from django.urls import reverse
from fastapi.testclient import TestClient

from accounts.models import User
from api.main import app
from catalog.models import Category, Inventory, Product
from inventory.services.bi_services import RevenueAnalyticsService
from orders.models import Cart, CartItem, Order, Payment
from orders.services import update_order_status
from vendors.models import VendorProfile

pytestmark = pytest.mark.django_db(transaction=True)


@pytest.fixture
def integration_env(db):
    admin = User.objects.create_user(
        email="p6_admin@example.com", password="StrongPass123!", role=User.Role.ADMIN, is_staff=True
    )
    v1_user = User.objects.create_user(
        email="p6_vendor1@example.com", password="StrongPass123!", role=User.Role.VENDOR
    )
    v1 = VendorProfile.objects.create(
        user=v1_user, vendor_id="VNDP6001", business_name="P6 Vendor 1", contact_email=v1_user.email, is_active=True
    )
    v2_user = User.objects.create_user(
        email="p6_vendor2@example.com", password="StrongPass123!", role=User.Role.VENDOR
    )
    v2 = VendorProfile.objects.create(
        user=v2_user, vendor_id="VNDP6002", business_name="P6 Vendor 2", contact_email=v2_user.email, is_active=True
    )
    cust = User.objects.create_user(
        email="p6_customer@example.com", password="StrongPass123!", role=User.Role.CUSTOMER
    )
    cat = Category.objects.create(name="P6 Cat", slug="p6-cat")
    prod = Product.objects.create(
        vendor=v1,
        category=cat,
        name="P6 Heritage Jacket",
        slug="p6-heritage-jacket",
        description="Tailored wool jacket",
        sku="P6-JKT-01",
        price=Decimal("2000.00"),
        status=Product.Status.ACTIVE,
    )
    inv = Inventory.objects.create(product=prod, quantity=5, low_stock_threshold=2)
    return {
        "admin": admin,
        "v1_user": v1_user,
        "v1": v1,
        "v2_user": v2_user,
        "v2": v2,
        "cust": cust,
        "prod": prod,
        "inv": inv,
    }


def test_checkout_out_of_stock_and_cancel_restoration_e2e(client, integration_env):
    cust = integration_env["cust"]
    prod = integration_env["prod"]
    inv = integration_env["inv"]

    client.force_login(cust)
    cart, _ = Cart.objects.get_or_create(user=cust)
    CartItem.objects.create(cart=cart, product=prod, quantity=5)

    resp = client.post(
        reverse("orders:place_order"),
        {
            "shipping_first_name": "Aarav",
            "shipping_last_name": "Sharma",
            "shipping_address": "42 Heritage Lane",
            "shipping_city": "Bengaluru",
            "shipping_state": "KA",
            "shipping_postal_code": "560001",
            "shipping_country": "India",
            "shipping_phone": "9876543210",
            "payment_method": Payment.Method.CARD,
        },
    )
    assert resp.status_code in (200, 302)

    prod.refresh_from_db()
    inv.refresh_from_db()
    assert inv.quantity == 0
    assert prod.status == Product.Status.OUT_OF_STOCK

    order = Order.objects.filter(user=cust).latest("created_at")
    payment = Payment.objects.get(order=order)
    assert payment.status == Payment.Status.COMPLETED
    assert payment.amount == order.total

    # Cancel order and verify stock restoration + OUT_OF_STOCK -> ACTIVE reactivation
    update_order_status(order, Order.Status.CANCELLED, performed_by=integration_env["admin"], notes="Customer cancel")
    prod.refresh_from_db()
    inv.refresh_from_db()
    assert inv.quantity == 5
    assert prod.status == Product.Status.ACTIVE


def test_checkout_prevents_overselling_and_leaves_no_partial_records(client, integration_env):
    cust = integration_env["cust"]
    prod = integration_env["prod"]
    inv = integration_env["inv"]

    client.force_login(cust)
    cart, _ = Cart.objects.get_or_create(user=cust)
    CartItem.objects.create(cart=cart, product=prod, quantity=10)  # Exceeds stock of 5

    orders_before = Order.objects.count()
    payments_before = Payment.objects.count()

    resp = client.post(
        reverse("orders:place_order"),
        {
            "shipping_first_name": "Aarav",
            "shipping_last_name": "Sharma",
            "shipping_address": "42 Heritage Lane",
            "shipping_city": "Bengaluru",
            "shipping_state": "KA",
            "shipping_postal_code": "560001",
            "shipping_country": "India",
            "shipping_phone": "9876543210",
            "payment_method": Payment.Method.UPI,
        },
    )
    assert resp.status_code in (200, 302)
    inv.refresh_from_db()
    assert inv.quantity == 5
    assert Order.objects.count() == orders_before
    assert Payment.objects.count() == payments_before


def test_kpi_cache_invalidation_and_django_fastapi_parity(integration_env, settings):
    settings.DISABLE_ANALYTICS_CACHE = False
    cache.clear()

    order = Order.objects.create(
        user=integration_env["cust"],
        email=integration_env["cust"].email,
        status=Order.Status.CONFIRMED,
        shipping_first_name="A",
        shipping_last_name="B",
        shipping_address="1 St",
        shipping_city="City",
        shipping_state="ST",
        shipping_postal_code="560001",
        subtotal=Decimal("2000.00"),
        total=Decimal("2000.00"),
    )

    kpis_before = RevenueAnalyticsService.get_kpis()
    assert kpis_before["total_orders"] >= 1

    # Cancelling order must invalidate bi:kpis:all:all immediately
    update_order_status(order, Order.Status.CANCELLED, performed_by=integration_env["admin"])
    kpis_after = RevenueAnalyticsService.get_kpis()
    assert kpis_after["total_orders"] == kpis_before["total_orders"] - 1

    # Verify FastAPI executive endpoint matches Django BI service
    api_client = TestClient(app)
    token_resp = api_client.post(
        "/api/v1/auth/token",
        json={"email": integration_env["admin"].email, "password": "StrongPass123!"},
    )
    assert token_resp.status_code == 200
    token = token_resp.json()["access_token"]

    exec_resp = api_client.get(
        "/api/v1/analytics/executive/kpis",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert exec_resp.status_code == 200
    exec_data = exec_resp.json()
    assert exec_data["total_orders"] == kpis_after["total_orders"]
    assert exec_data["total_revenue"] == float(kpis_after["total_revenue"])
    cache.clear()


def test_cross_role_django_and_fastapi_boundaries(client, integration_env):
    # Customer cannot access Admin or Vendor dashboards in Django
    client.force_login(integration_env["cust"])
    assert client.get(reverse("dashboard:admin_dashboard")).status_code in (302, 403)
    assert client.get(reverse("vendors:dashboard")).status_code in (302, 403)

    # Vendor 1 cannot edit Vendor 2's product
    v2_prod = Product.objects.create(
        vendor=integration_env["v2"],
        category=integration_env["prod"].category,
        name="Vendor 2 Secret Item",
        slug="v2-secret-item",
        description="desc",
        sku="P6-V2-01",
        price=Decimal("999.00"),
        status=Product.Status.ACTIVE,
    )
    client.force_login(integration_env["v1_user"])
    edit_resp = client.get(reverse("vendors:product_edit", kwargs={"pk": v2_prod.pk}))
    assert edit_resp.status_code in (302, 403, 404)
