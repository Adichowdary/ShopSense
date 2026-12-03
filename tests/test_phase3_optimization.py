"""
Phase 3 Optimization & Business Intelligence Regression Tests.
Verifies N+1 query elimination, out-of-stock recommendation filtering,
forecast vendor isolation, honest unavailable metrics, and BI caching.
"""

from decimal import Decimal

import pytest
from django.core.cache import cache
from django.db import connection
from django.test.utils import CaptureQueriesContext
from fastapi.testclient import TestClient

from accounts.models import User
from api.auth import create_api_token
from api.main import app
from api.routers.vendor import get_vendor_inventory_summary
from catalog.models import Category, Inventory, Product
from inventory.models import ReplenishmentRequest, Warehouse
from inventory.services.bi_services import RevenueAnalyticsService
from inventory.services.recommendation_services import RecommendationService
from orders.models import Order, OrderItem
from vendors.models import VendorProfile

pytestmark = pytest.mark.django_db(transaction=True)


@pytest.fixture
def phase3_data(db):
    admin = User.objects.create_user(
        email="p3_admin@example.com", password="Pass123!", role=User.Role.ADMIN, is_staff=True
    )
    v1_user = User.objects.create_user(email="p3_v1@example.com", password="Pass123!", role=User.Role.VENDOR)
    v1 = VendorProfile.objects.create(
        user=v1_user, vendor_id="VNDP3001", business_name="V1", contact_email=v1_user.email, is_active=True
    )
    v2_user = User.objects.create_user(email="p3_v2@example.com", password="Pass123!", role=User.Role.VENDOR)
    v2 = VendorProfile.objects.create(
        user=v2_user, vendor_id="VNDP3002", business_name="V2", contact_email=v2_user.email, is_active=True
    )
    cust = User.objects.create_user(email="p3_cust@example.com", password="Pass123!", role=User.Role.CUSTOMER)
    cat = Category.objects.create(name="P3Cat", slug="p3cat")

    products = []
    for i in range(6):
        p = Product.objects.create(
            vendor=v1 if i < 4 else v2,
            category=cat,
            name=f"P3 Item {i}",
            slug=f"p3-item-{i}",
            description="desc",
            sku=f"P3-SKU-{i}",
            price=Decimal("250.00"),
            status=Product.Status.ACTIVE,
        )
        # Make item 3 out of stock
        qty = 0 if i == 3 else 15
        Inventory.objects.create(product=p, quantity=qty, low_stock_threshold=5)
        products.append(p)

    order = Order.objects.create(
        user=cust,
        email=cust.email,
        status=Order.Status.DELIVERED,
        shipping_first_name="P3",
        shipping_last_name="Buyer",
        shipping_address="1 Main St",
        shipping_city="City",
        shipping_state="ST",
        shipping_postal_code="560001",
        subtotal=Decimal("1000.00"),
        total=Decimal("1000.00"),
    )
    for idx in range(4):
        OrderItem.objects.create(
            order=order,
            product=products[idx],
            vendor=products[idx].vendor,
            product_name=products[idx].name,
            product_sku=products[idx].sku,
            quantity=2 + idx,
            unit_price=Decimal("250.00"),
            total_price=Decimal(str((2 + idx) * 250)),
        )

    return {
        "admin": admin,
        "v1_user": v1_user,
        "v1": v1,
        "v2_user": v2_user,
        "v2": v2,
        "cust": cust,
        "products": products,
    }


def test_popular_recommendations_constant_queries_and_in_stock_only(phase3_data):
    with CaptureQueriesContext(connection) as ctx:
        recs = RecommendationService.get_popular_products(limit=10)

    # Constant query count (2 queries: aggregate + in_bulk), no N+1
    assert len(ctx) <= 3
    rec_skus = {r["product"].sku for r in recs}
    # Out-of-stock item P3-SKU-3 must NOT be recommended
    assert "P3-SKU-3" not in rec_skus
    assert len(recs) >= 3


def test_vendor_inventory_uses_sql_aggregation(phase3_data):
    v1_user = phase3_data["v1_user"]
    with CaptureQueriesContext(connection) as ctx:
        summary = get_vendor_inventory_summary(vendor_id=None, user=v1_user)

    assert len(ctx) <= 3
    assert summary.total_stock_on_hand == 45  # 3 * 15 + 0
    assert summary.out_of_stock_items_count == 1


def test_forecast_vendor_isolation_and_honest_accuracy(phase3_data):
    client = TestClient(app)
    v1_headers = {"Authorization": f"Bearer {create_api_token(phase3_data['v1_user'])}"}
    v2_product = phase3_data["products"][4]

    # Vendor 1 cannot forecast Vendor 2's product
    forbidden = client.get(
        f"/api/v1/analytics/forecast/demand?product_id={v2_product.id}",
        headers=v1_headers,
    )
    assert forbidden.status_code == 403

    # Forecast accuracy returns None instead of fabricated 85.0 when no models exist
    acc_resp = client.get("/api/v1/analytics/forecast/accuracy", headers=v1_headers)
    assert acc_resp.status_code == 200
    body = acc_resp.json()
    assert body["overall_accuracy"] is None
    assert body["wape"] is None
    assert body["model_version"] == "unavailable"

    # Replenishment isolation
    wh = Warehouse.objects.create(name="Main WH", code="MWH1")
    ReplenishmentRequest.objects.create(
        product=v2_product,
        warehouse=wh,
        observed_stock=1,
        reorder_point=10,
        suggested_quantity=20,
        status=ReplenishmentRequest.Status.SUGGESTED,
    )
    rep_resp = client.get("/api/v1/analytics/forecast/replenishment", headers=v1_headers)
    assert rep_resp.status_code == 200
    assert all(item["product_id"] != v2_product.id for item in rep_resp.json())


def test_bi_kpis_cache_reduces_queries_to_zero(phase3_data, settings):
    settings.DISABLE_ANALYTICS_CACHE = False
    cache.clear()

    with CaptureQueriesContext(connection) as first_ctx:
        first = RevenueAnalyticsService.get_kpis()
    assert len(first_ctx) > 0

    with CaptureQueriesContext(connection) as second_ctx:
        second = RevenueAnalyticsService.get_kpis()
    assert len(second_ctx) == 0
    assert first == second
    cache.clear()
