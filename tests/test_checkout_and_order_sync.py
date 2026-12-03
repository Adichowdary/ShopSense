"""
Comprehensive Regression & Integration Tests for Checkout Address Validation
and Customer <-> Vendor <-> Admin Order Synchronization.
"""

from decimal import Decimal

import pytest
from django.core.cache import cache
from django.urls import reverse

from accounts.models import User
from catalog.models import Category, Inventory, Product
from inventory.services.bi_services import RevenueAnalyticsService
from orders.models import Address, Cart, CartItem, Order, OrderItem, Payment
from vendors.models import VendorProfile

pytestmark = pytest.mark.django_db(transaction=True)


@pytest.fixture
def sync_env(db):
    admin = User.objects.create_user(
        email="sync_admin@example.com", password="Pass123!", role=User.Role.ADMIN, is_staff=True
    )
    v1_user = User.objects.create_user(
        email="sync_v1@example.com", password="Pass123!", role=User.Role.VENDOR
    )
    v1 = VendorProfile.objects.create(
        user=v1_user, vendor_id="VNDSYN01", business_name="Sync Vendor One", contact_email=v1_user.email, is_active=True
    )
    v2_user = User.objects.create_user(
        email="sync_v2@example.com", password="Pass123!", role=User.Role.VENDOR
    )
    v2 = VendorProfile.objects.create(
        user=v2_user, vendor_id="VNDSYN02", business_name="Sync Vendor Two", contact_email=v2_user.email, is_active=True
    )
    cust1 = User.objects.create_user(
        email="sync_cust1@example.com", password="Pass123!", role=User.Role.CUSTOMER, first_name="Adi", last_name="Jasti"
    )
    cust2 = User.objects.create_user(
        email="sync_cust2@example.com", password="Pass123!", role=User.Role.CUSTOMER, first_name="Other", last_name="User"
    )
    cat = Category.objects.create(name="Sync Cat", slug="sync-cat")
    p1 = Product.objects.create(
        vendor=v1, category=cat, name="Vendor1 Watch", slug="v1-watch",
        description="Watch", sku="SYN-V1-01", price=Decimal("1000.00"), status=Product.Status.ACTIVE,
    )
    inv1 = Inventory.objects.create(product=p1, quantity=5, low_stock_threshold=2)

    p2 = Product.objects.create(
        vendor=v2, category=cat, name="Vendor2 Lamp", slug="v2-lamp",
        description="Lamp", sku="SYN-V2-01", price=Decimal("500.00"), status=Product.Status.ACTIVE,
    )
    inv2 = Inventory.objects.create(product=p2, quantity=5, low_stock_threshold=2)

    return {
        "admin": admin,
        "v1_user": v1_user,
        "v1": v1,
        "v2_user": v2_user,
        "v2": v2,
        "cust1": cust1,
        "cust2": cust2,
        "p1": p1,
        "inv1": inv1,
        "p2": p2,
        "inv2": inv2,
    }


def _add_to_cart(user, product, qty=1):
    cart, _ = Cart.objects.get_or_create(user=user)
    CartItem.objects.create(cart=cart, product=product, quantity=qty)
    return cart


def test_checkout_without_address_or_invalid_address_rejected(client, sync_env):
    cust1 = sync_env["cust1"]
    cust2 = sync_env["cust2"]
    p1 = sync_env["p1"]
    inv1 = sync_env["inv1"]
    _add_to_cart(cust1, p1, qty=2)

    other_addr = Address.objects.create(
        user=cust2, first_name="Other", last_name="User", phone="9999999999",
        street_address="99 Other St", city="Delhi", state="DL", postal_code="110001", country="India",
    )

    client.force_login(cust1)

    # 1. Checkout with no saved address and empty form
    r1 = client.post(reverse("orders:place_order"), {}, follow=True)
    assert Order.objects.count() == 0
    assert Payment.objects.count() == 0
    inv1.refresh_from_db()
    assert inv1.quantity == 5
    assert "Please add a delivery address before placing your order." in r1.content.decode()

    # 2. Checkout with invalid/incomplete address fields
    r2 = client.post(reverse("orders:place_order"), {
        "shipping_first_name": "Adi",
        "shipping_last_name": "Jasti",
        "shipping_phone": "12",
        "shipping_address": "abc",
        "shipping_city": "",
        "shipping_state": "KA",
        "shipping_postal_code": "1",
    })
    assert r2.status_code == 302
    assert Order.objects.count() == 0
    inv1.refresh_from_db()
    assert inv1.quantity == 5

    # 3. Attempt to use another customer's address ID
    r3 = client.post(reverse("orders:place_order"), {"address_id": str(other_addr.pk)})
    assert r3.status_code == 302
    assert Order.objects.count() == 0

    # 4. Non-numeric address ID must not crash with 500
    r4 = client.post(reverse("orders:place_order"), {"address_id": "not-an-int"})
    assert r4.status_code == 302
    assert Order.objects.count() == 0

    # 5. Incomplete saved address on own account must be rejected
    incomplete_addr = Address.objects.create(
        user=cust1, first_name="Adi", last_name="Jasti", phone="12",
        street_address="x", city="", state="", postal_code="", country="",
    )
    r5 = client.post(reverse("orders:place_order"), {"address_id": str(incomplete_addr.pk)})
    assert r5.status_code == 302
    assert Order.objects.count() == 0


def test_checkout_with_saved_and_new_address_and_duplicate_prevention(client, sync_env):
    cust1 = sync_env["cust1"]
    p1 = sync_env["p1"]
    inv1 = sync_env["inv1"]
    _add_to_cart(cust1, p1, qty=1)

    client.force_login(cust1)
    get_resp = client.get(reverse("orders:checkout"))
    assert get_resp.status_code == 200
    token = get_resp.context["checkout_token"]

    # Checkout with newly created address (save_address=1)
    post_data = {
        "checkout_token": token,
        "shipping_first_name": "Adi",
        "shipping_last_name": "Jasti",
        "shipping_phone": "+91 9876543210",
        "shipping_address": "42 Heritage Residency, MG Road",
        "shipping_city": "Bengaluru",
        "shipping_state": "Karnataka",
        "shipping_postal_code": "560001",
        "shipping_country": "India",
        "save_address": "1",
        "payment_method": Payment.Method.UPI,
    }
    resp = client.post(reverse("orders:place_order"), post_data)
    assert resp.status_code == 302
    assert Order.objects.filter(user=cust1).count() == 1
    assert Address.objects.filter(user=cust1).count() == 1
    inv1.refresh_from_db()
    assert inv1.quantity == 4

    # Duplicate submission with same checkout_token must not create a second order
    _add_to_cart(cust1, p1, qty=1)
    dup_resp = client.post(reverse("orders:place_order"), post_data)
    assert dup_resp.status_code == 302
    assert Order.objects.filter(user=cust1).count() == 1
    inv1.refresh_from_db()
    assert inv1.quantity == 4

    # Checkout with saved address_id succeeds
    saved_addr = Address.objects.get(user=cust1)
    get_resp2 = client.get(reverse("orders:checkout"))
    token2 = get_resp2.context["checkout_token"]
    resp2 = client.post(reverse("orders:place_order"), {
        "checkout_token": token2,
        "address_id": str(saved_addr.pk),
        "payment_method": Payment.Method.CARD,
    })
    assert resp2.status_code == 302
    assert Order.objects.filter(user=cust1).count() == 2
    inv1.refresh_from_db()
    assert inv1.quantity == 3


def test_full_multivendor_order_sync_vendor_admin_customer_and_cache(client, sync_env, settings):
    settings.DISABLE_ANALYTICS_CACHE = False
    cache.clear()

    cust1 = sync_env["cust1"]
    p1, p2 = sync_env["p1"], sync_env["p2"]
    inv1, inv2 = sync_env["inv1"], sync_env["inv2"]
    _add_to_cart(cust1, p1, qty=5)  # drains p1 to 0 -> OUT_OF_STOCK
    _add_to_cart(cust1, p2, qty=2)

    kpis_before = RevenueAnalyticsService.get_kpis()
    assert kpis_before["total_orders"] == 0

    client.force_login(cust1)
    resp = client.post(reverse("orders:place_order"), {
        "shipping_first_name": "Adi",
        "shipping_last_name": "Jasti",
        "shipping_phone": "9876543210",
        "shipping_address": "12 Residency Road",
        "shipping_city": "Bengaluru",
        "shipping_state": "Karnataka",
        "shipping_postal_code": "560001",
        "payment_method": Payment.Method.CARD,
    })
    assert resp.status_code == 302

    order = Order.objects.get(user=cust1)
    assert order.items.count() == 2
    p1.refresh_from_db()
    inv1.refresh_from_db()
    inv2.refresh_from_db()
    assert inv1.quantity == 0
    assert p1.status == Product.Status.OUT_OF_STOCK
    assert inv2.quantity == 3

    # Cache invalidated automatically after checkout
    kpis_after = RevenueAnalyticsService.get_kpis()
    assert kpis_after["total_orders"] == 1

    # Vendor 1 sees order on dashboard & order list, and only Vendor 1's item
    client.force_login(sync_env["v1_user"])
    v1_dash = client.get(reverse("vendors:dashboard"))
    assert v1_dash.status_code == 200
    assert order.order_number in v1_dash.content.decode()
    assert v1_dash.context["stats"]["total_orders"] == 1
    assert v1_dash.context["stats"]["pending_orders"] == 1

    v1_detail = client.get(reverse("vendors:order_detail", kwargs={"order_number": order.order_number}))
    assert v1_detail.status_code == 200
    assert "Vendor1 Watch" in v1_detail.content.decode()
    assert "Vendor2 Lamp" not in v1_detail.content.decode()

    # Vendor 1 cannot update Vendor 2's item
    v2_item = OrderItem.objects.get(order=order, vendor=sync_env["v2"])
    forbidden_fulfill = client.post(
        reverse("vendors:order_item_fulfill", kwargs={"order_number": order.order_number, "item_pk": v2_item.pk}),
        {"status": OrderItem.Status.CONFIRMED},
    )
    assert forbidden_fulfill.status_code == 404

    # Vendor 1 advances own item: PENDING -> CONFIRMED -> PROCESSING -> SHIPPED
    v1_item = OrderItem.objects.get(order=order, vendor=sync_env["v1"])
    for st in (OrderItem.Status.CONFIRMED, OrderItem.Status.PROCESSING, OrderItem.Status.SHIPPED):
        r = client.post(
            reverse("vendors:order_item_fulfill", kwargs={"order_number": order.order_number, "item_pk": v1_item.pk}),
            {"status": st},
        )
        assert r.status_code == 302
    v1_item.refresh_from_db()
    assert v1_item.status == OrderItem.Status.SHIPPED

    # Admin sees order and updates status to PROCESSING -> SHIPPED -> CANCELLED? (No, SHIPPED -> DELIVERED or CANCELLED)
    client.force_login(sync_env["admin"])
    admin_list = client.get(reverse("dashboard:order_list"))
    assert admin_list.status_code == 200
    assert order.order_number in admin_list.content.decode()

    # Admin cancels order -> restores remaining un-delivered stock (both v1 shipped and v2 pending) & reactivates p1
    cancel_resp = client.post(
        reverse("dashboard:order_status_update", kwargs={"order_number": order.order_number}),
        {"status": Order.Status.CANCELLED, "admin_notes": "Cancelled by admin"},
    )
    assert cancel_resp.status_code == 302
    order.refresh_from_db()
    p1.refresh_from_db()
    inv1.refresh_from_db()
    inv2.refresh_from_db()
    assert order.status == Order.Status.CANCELLED
    assert inv1.quantity == 5
    assert inv2.quantity == 5
    assert p1.status == Product.Status.ACTIVE

    # Customer order history shows latest CANCELLED status
    client.force_login(cust1)
    cust_orders = client.get(reverse("orders:order_list"))
    assert cust_orders.status_code == 200
    assert order.order_number in cust_orders.content.decode()
    assert "Cancelled" in cust_orders.content.decode()
    cache.clear()
