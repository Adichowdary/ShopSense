"""
Comprehensive tests for Payment Integrity & Transaction Security (SS-CRIT-01):
- Online payments stay PENDING until verified by HMAC-SHA256 webhook
- Signature, replay window, amount, currency, and order reference validation
- Idempotent duplicate webhooks and duplicate checkout prevention
- Refund request (REFUND_PENDING) vs provider-confirmed refund (REFUNDED)
- COD preservation, provider unavailable (503), rollback, and inventory consistency
"""

import json
import time
from decimal import Decimal
from unittest.mock import patch

import pytest
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.test import override_settings
from django.urls import reverse

from catalog.models import Category, Inventory, Product
from orders.models import Address, Cart, CartItem, Order, Payment
from orders.payment_service import compute_webhook_signature, request_refund
from orders.services import update_order_status
from vendors.models import VendorProfile

User = get_user_model()
TEST_WEBHOOK_SECRET = "test-webhook-signing-secret-0123456789"


@pytest.fixture
def payment_env(db):
    admin = User.objects.create_user(
        email="pay.admin@shopsense.test",
        password="TestPass123!",
        role="ADMIN",
        is_staff=True,
        is_superuser=True,
    )
    cust = User.objects.create_user(
        email="pay.cust@shopsense.test",
        password="TestPass123!",
        role="CUSTOMER",
    )
    v_user = User.objects.create_user(
        email="pay.vendor@shopsense.test",
        password="TestPass123!",
        role="VENDOR",
    )
    vendor = VendorProfile.objects.create(
        user=v_user,
        vendor_id="VNDPAY01",
        business_name="Pay Vendor",
        contact_email="pay.vendor@shopsense.test",
        is_active=True,
    )
    cat = Category.objects.create(name="Pay Cat", slug="pay-cat", is_active=True)
    prod = Product.objects.create(
        vendor=vendor,
        category=cat,
        name="Pay Product",
        slug="pay-product",
        sku="PAY-SKU-1",
        price=Decimal("500.00"),
        status=Product.Status.ACTIVE,
    )
    inv = Inventory.objects.create(product=prod, quantity=10)
    addr = Address.objects.create(
        user=cust,
        first_name="Pay",
        last_name="Customer",
        phone="9876543210",
        street_address="123 MG Road",
        city="Bengaluru",
        state="KA",
        postal_code="560001",
        country="India",
        is_default=True,
    )
    return {"admin": admin, "cust": cust, "prod": prod, "inv": inv, "addr": addr}


def _place_online_order(client, env, method=Payment.Method.CARD):
    cart, _ = Cart.objects.get_or_create(user=env["cust"])
    CartItem.objects.create(cart=cart, product=env["prod"], quantity=2)
    client.force_login(env["cust"])
    client.get(reverse("orders:checkout"))
    token = client.session.get("checkout_token", "")
    resp = client.post(
        reverse("orders:place_order"),
        {"address_id": env["addr"].pk, "payment_method": method, "checkout_token": token},
    )
    assert resp.status_code == 302
    order = Order.objects.filter(user=env["cust"]).latest("created_at")
    payment = Payment.objects.get(order=order)
    return order, payment


def _post_webhook(client, payload_dict, secret=TEST_WEBHOOK_SECRET, ts=None, sig=None):
    raw = json.dumps(payload_dict).encode("utf-8")
    ts_str = str(ts if ts is not None else int(time.time()))
    signature = sig if sig is not None else compute_webhook_signature(raw, ts_str, secret)
    return client.post(
        reverse("orders:payment_webhook"),
        data=raw,
        content_type="application/json",
        HTTP_X_PAYMENT_SIGNATURE=signature,
        HTTP_X_PAYMENT_TIMESTAMP=ts_str,
    )


class TestPaymentIntegrity:
    @override_settings(PAYMENT_WEBHOOK_SECRET=TEST_WEBHOOK_SECRET)
    def test_1_successful_verified_payment(self, client, payment_env):
        order, payment = _place_online_order(client, payment_env, Payment.Method.UPI)
        # Never COMPLETED on checkout submit alone
        assert payment.status == Payment.Status.PENDING

        resp = _post_webhook(
            client,
            {
                "event": "payment.succeeded",
                "order_number": order.order_number,
                "payment_id": payment.payment_id,
                "amount": str(payment.amount),
                "currency": "INR",
            },
        )
        assert resp.status_code == 200
        payment.refresh_from_db()
        assert payment.status == Payment.Status.COMPLETED
        assert payment.completed_at is not None

    @override_settings(PAYMENT_WEBHOOK_SECRET=TEST_WEBHOOK_SECRET)
    def test_2_failed_payment(self, client, payment_env):
        order, payment = _place_online_order(client, payment_env, Payment.Method.CARD)
        resp = _post_webhook(
            client,
            {
                "event": "payment.failed",
                "order_number": order.order_number,
                "payment_id": payment.payment_id,
                "amount": str(payment.amount),
                "currency": "INR",
                "reason": "Insufficient funds",
            },
        )
        assert resp.status_code == 200
        payment.refresh_from_db()
        assert payment.status == Payment.Status.FAILED
        assert "Insufficient funds" in payment.failure_reason

    @override_settings(PAYMENT_WEBHOOK_SECRET=TEST_WEBHOOK_SECRET)
    def test_3_invalid_webhook_signature(self, client, payment_env):
        order, payment = _place_online_order(client, payment_env)
        resp = _post_webhook(
            client,
            {
                "event": "payment.succeeded",
                "order_number": order.order_number,
                "payment_id": payment.payment_id,
                "amount": str(payment.amount),
                "currency": "INR",
            },
            sig="invalid-signature",
        )
        assert resp.status_code == 401
        payment.refresh_from_db()
        assert payment.status == Payment.Status.PENDING

    @override_settings(PAYMENT_WEBHOOK_SECRET=TEST_WEBHOOK_SECRET)
    def test_4_incorrect_payment_amount(self, client, payment_env):
        order, payment = _place_online_order(client, payment_env)
        resp = _post_webhook(
            client,
            {
                "event": "payment.succeeded",
                "order_number": order.order_number,
                "payment_id": payment.payment_id,
                "amount": "1.00",
                "currency": "INR",
            },
        )
        assert resp.status_code == 400
        payment.refresh_from_db()
        assert payment.status == Payment.Status.PENDING

    @override_settings(PAYMENT_WEBHOOK_SECRET=TEST_WEBHOOK_SECRET)
    def test_5_incorrect_currency(self, client, payment_env):
        order, payment = _place_online_order(client, payment_env)
        resp = _post_webhook(
            client,
            {
                "event": "payment.succeeded",
                "order_number": order.order_number,
                "payment_id": payment.payment_id,
                "amount": str(payment.amount),
                "currency": "USD",
            },
        )
        assert resp.status_code == 400
        payment.refresh_from_db()
        assert payment.status == Payment.Status.PENDING

    @override_settings(PAYMENT_WEBHOOK_SECRET=TEST_WEBHOOK_SECRET)
    def test_6_unknown_order_reference(self, client, payment_env):
        resp = _post_webhook(
            client,
            {
                "event": "payment.succeeded",
                "order_number": "ORD-NONEXISTENT",
                "payment_id": "PAY-NONEXISTENT",
                "amount": "500.00",
                "currency": "INR",
            },
        )
        assert resp.status_code == 400

    @override_settings(PAYMENT_WEBHOOK_SECRET=TEST_WEBHOOK_SECRET)
    def test_7_duplicate_webhook_is_idempotent(self, client, payment_env):
        order, payment = _place_online_order(client, payment_env)
        payload = {
            "event": "payment.succeeded",
            "order_number": order.order_number,
            "payment_id": payment.payment_id,
            "amount": str(payment.amount),
            "currency": "INR",
        }
        r1 = _post_webhook(client, payload)
        r2 = _post_webhook(client, payload)
        assert r1.status_code == 200
        assert r2.status_code == 200
        assert r2.json()["status"] == "idempotent_noop"
        payment.refresh_from_db()
        assert payment.status == Payment.Status.COMPLETED

    @override_settings(PAYMENT_WEBHOOK_SECRET=TEST_WEBHOOK_SECRET)
    def test_8_replayed_expired_webhook_rejected(self, client, payment_env):
        order, payment = _place_online_order(client, payment_env)
        old_ts = int(time.time()) - 600
        resp = _post_webhook(
            client,
            {
                "event": "payment.succeeded",
                "order_number": order.order_number,
                "payment_id": payment.payment_id,
                "amount": str(payment.amount),
                "currency": "INR",
            },
            ts=old_ts,
        )
        assert resp.status_code == 401
        payment.refresh_from_db()
        assert payment.status == Payment.Status.PENDING

    def test_9_duplicate_checkout_submission_prevented(self, client, payment_env):
        cart, _ = Cart.objects.get_or_create(user=payment_env["cust"])
        CartItem.objects.create(cart=cart, product=payment_env["prod"], quantity=1)
        client.force_login(payment_env["cust"])
        client.get(reverse("orders:checkout"))
        tok = client.session.get("checkout_token", "")
        r1 = client.post(reverse("orders:place_order"), {"address_id": payment_env["addr"].pk, "checkout_token": tok})
        r2 = client.post(reverse("orders:place_order"), {"address_id": payment_env["addr"].pk, "checkout_token": tok})
        assert r1.status_code == 302
        assert r2.status_code == 302
        assert Order.objects.filter(user=payment_env["cust"]).count() == 1
        assert Payment.objects.filter(order__user=payment_env["cust"]).count() == 1

    @override_settings(PAYMENT_WEBHOOK_SECRET=TEST_WEBHOOK_SECRET)
    def test_10_refund_requested_not_marked_refunded_without_confirmation(self, client, payment_env):
        order, payment = _place_online_order(client, payment_env)
        _post_webhook(
            client,
            {
                "event": "payment.succeeded",
                "order_number": order.order_number,
                "payment_id": payment.payment_id,
                "amount": str(payment.amount),
                "currency": "INR",
            },
        )
        update_order_status(order, Order.Status.CANCELLED, performed_by=payment_env["admin"])
        req_pay = request_refund(order, performed_by=payment_env["admin"], reason="Customer requested")
        assert req_pay.status == Payment.Status.REFUND_PENDING
        with pytest.raises(ValidationError):
            update_order_status(order, Order.Status.REFUNDED, performed_by=payment_env["admin"])

    @override_settings(PAYMENT_WEBHOOK_SECRET=TEST_WEBHOOK_SECRET)
    def test_11_verified_refund_webhook_confirms_refund(self, client, payment_env):
        order, payment = _place_online_order(client, payment_env)
        _post_webhook(
            client,
            {
                "event": "payment.succeeded",
                "order_number": order.order_number,
                "payment_id": payment.payment_id,
                "amount": str(payment.amount),
                "currency": "INR",
            },
        )
        update_order_status(order, Order.Status.CANCELLED, performed_by=payment_env["admin"])
        request_refund(order, performed_by=payment_env["admin"])
        r_ref = _post_webhook(
            client,
            {
                "event": "refund.succeeded",
                "order_number": order.order_number,
                "payment_id": payment.payment_id,
                "amount": str(payment.amount),
                "currency": "INR",
            },
        )
        assert r_ref.status_code == 200
        payment.refresh_from_db()
        order.refresh_from_db()
        assert payment.status == Payment.Status.REFUNDED
        assert order.status == Order.Status.REFUNDED

    @override_settings(PAYMENT_WEBHOOK_SECRET=TEST_WEBHOOK_SECRET)
    def test_12_duplicate_refund_attempt_blocked(self, client, payment_env):
        order, payment = _place_online_order(client, payment_env)
        _post_webhook(
            client,
            {
                "event": "payment.succeeded",
                "order_number": order.order_number,
                "payment_id": payment.payment_id,
                "amount": str(payment.amount),
                "currency": "INR",
            },
        )
        request_refund(order, performed_by=payment_env["admin"])
        with pytest.raises(ValidationError):
            request_refund(order, performed_by=payment_env["admin"])

    def test_13_cod_checkout_preserved_as_pending(self, client, payment_env):
        order, payment = _place_online_order(client, payment_env, Payment.Method.COD)
        assert payment.method == Payment.Method.COD
        assert payment.status == Payment.Status.PENDING
        assert payment.gateway_response.get("mode") == "cash_on_delivery"

    @override_settings(PAYMENT_WEBHOOK_SECRET="")
    def test_14_payment_provider_unavailable_returns_503(self, client, payment_env):
        order, payment = _place_online_order(client, payment_env)
        resp = _post_webhook(
            client,
            {
                "event": "payment.succeeded",
                "order_number": order.order_number,
                "payment_id": payment.payment_id,
                "amount": str(payment.amount),
                "currency": "INR",
            },
        )
        assert resp.status_code == 503
        payment.refresh_from_db()
        assert payment.status == Payment.Status.PENDING

    def test_15_database_transaction_rollback_leaves_clean_state(self, client, payment_env):
        cart, _ = Cart.objects.get_or_create(user=payment_env["cust"])
        CartItem.objects.create(cart=cart, product=payment_env["prod"], quantity=2)
        client.force_login(payment_env["cust"])
        with patch("orders.views.Payment.objects.create", side_effect=RuntimeError("db failure")):
            resp = client.post(
                reverse("orders:place_order"),
                {"address_id": payment_env["addr"].pk, "payment_method": Payment.Method.CARD},
            )
        assert resp.status_code == 302
        payment_env["inv"].refresh_from_db()
        assert payment_env["inv"].quantity == 10
        assert Order.objects.filter(user=payment_env["cust"]).count() == 0
        assert Payment.objects.filter(order__user=payment_env["cust"]).count() == 0

    def test_16_cancellation_restores_inventory_exactly_once(self, client, payment_env):
        order, _ = _place_online_order(client, payment_env)
        payment_env["inv"].refresh_from_db()
        assert payment_env["inv"].quantity == 8
        update_order_status(order, Order.Status.CANCELLED, performed_by=payment_env["admin"])
        payment_env["inv"].refresh_from_db()
        assert payment_env["inv"].quantity == 10
        # Repeated cancellation must be an idempotent no-op and not restore stock twice
        update_order_status(order, Order.Status.CANCELLED, performed_by=payment_env["admin"])
        payment_env["inv"].refresh_from_db()
        assert payment_env["inv"].quantity == 10
