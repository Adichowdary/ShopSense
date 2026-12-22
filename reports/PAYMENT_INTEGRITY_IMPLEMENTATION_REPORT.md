# ShopSense – Payment Integrity and Transaction Security Implementation Report

**Date:** 2026-12-22
**Issue Fixed:** `SS-CRIT-01` from `reports/MASTER_PRODUCTION_READINESS_AUDIT.md`
**Status:** Implemented & verified locally (not committed, pushed, or deployed)

---

## 1. Original Defects

1. **`orders/views.py` (`PlaceOrderView`):** Non-COD online payments (`CARD`, `UPI`, `NET_BANKING`, `WALLET`) were marked `Payment.Status.COMPLETED` immediately upon checkout submission without any payment gateway verification.
2. **`orders/services.py` (`update_order_status`):** Transitioning an order to `Order.Status.REFUNDED` automatically marked `COMPLETED` payments `Payment.Status.REFUNDED` without provider confirmation.
3. **`orders/models.py` (`Payment.Status`):** Lacked a `REFUND_PENDING` state to separate refund requests from provider-confirmed refunds.

---

## 2. Payment State Machine & Gateway Status

- **Updated `Payment.Status` choices (`orders/models.py` + `orders/migrations/0004_alter_payment_status.py`):**
  `PENDING`, `PROCESSING`, `COMPLETED`, `FAILED`, `REFUND_PENDING`, `REFUNDED`
- **Gateway Integration Status:** No commercial payment gateway (e.g., Razorpay/Stripe) is configured yet.
  - **COD (`Payment.Method.COD`):** Preserved as `Payment.Status.PENDING` (`gateway_response: {"mode": "cash_on_delivery"}`).
  - **Online Payments (`CARD`, `UPI`, `NET_BANKING`, `WALLET`):** Created as `Payment.Status.PENDING` (`gateway_response: {"mode": "pending_gateway_verification", "provider": "unconfigured"}`) and **never** marked `COMPLETED` on checkout submit.

---

## 3. Security Protections & Refund Workflow

Implemented in **`orders/payment_service.py`** and **`orders/views.py` (`PaymentWebhookView` at `/orders/payments/webhook/`)**:

1. **HMAC-SHA256 Webhook Verification (`verify_webhook_signature`):**
   - Verifies `X-Payment-Signature` over `<timestamp>.<payload>` using `hmac.compare_digest` and `settings.PAYMENT_WEBHOOK_SECRET`.
   - Returns **HTTP 503** if `PAYMENT_WEBHOOK_SECRET` is unconfigured (fail closed).
   - Rejects expired/replayed timestamps outside `±300s` (**HTTP 401**).
2. **Strict Payload & Idempotency Validation (`process_payment_webhook`):**
   - Runs inside `transaction.atomic()` with `Payment.objects.select_for_update()` and `Order.objects.select_for_update()`.
   - Validates exact `Decimal` `amount`, `currency`, `order_number`, and `payment_id` (**HTTP 400** on mismatch/unknown).
   - Duplicate `payment.succeeded`, `payment.failed`, and `refund.succeeded` events return `200` `{"status": "idempotent_noop"}`.
3. **Refund Integrity (`request_refund` + `update_order_status`):**
   - `request_refund()` transitions `COMPLETED` → `REFUND_PENDING` (validates `0 < amount <= payment.amount`, blocks duplicate refund requests, writes `AuditLog`).
   - `update_order_status(order, Order.Status.REFUNDED)` raises `ValidationError` if any `COMPLETED` or `REFUND_PENDING` payment has not been confirmed `REFUNDED` via `refund.succeeded` webhook.

---

## 4. Inventory & Transaction Consistency

- Preserved `Cart.objects.select_for_update()` + `Inventory.objects.select_for_update()` inside `transaction.atomic()`.
- Verified DB transaction rollback on payment creation failure leaves `0` orders, `0` payments, and unchanged inventory.
- Verified order cancellation restores inventory exactly once; repeated cancellation is an idempotent no-op.

---

## 5. Tests & Verification Results

- **`tests/test_payment_integrity.py`:** **16 new tests passing** covering verified payment, failed payment, invalid signature (`401`), amount mismatch (`400`), currency mismatch (`400`), unknown order (`400`), duplicate webhook idempotency, expired replay (`401`), duplicate checkout prevention, unconfirmed refund rejection, verified refund (`REFUND_PENDING` → `REFUNDED`), duplicate refund block, COD checkout, provider unavailable (`503`), transaction rollback, and single-restoration inventory consistency.
- **`tests/test_phase6_integration.py`:** Updated line 102 assertion from `COMPLETED` to `PENDING` to match non-COD checkout integrity.
- **`manage.py check`:** `System check identified no issues (0 silenced).` (**PASS**)
- **`manage.py makemigrations --check --dry-run`:** `No changes detected` (**PASS**)
- **`pytest tests/ --tb=short -q`:** **`399 passed in 21.32s`**, `0 failed`, `0 skipped` (**PASS**)
- **`git diff --check`:** clean (**PASS**)

---

## 6. Remaining Limitations

- A commercial payment provider (e.g., Razorpay/Stripe) and `PAYMENT_WEBHOOK_SECRET` are not yet configured in Render; until integrated, online payments remain `PENDING` rather than simulating real money.
