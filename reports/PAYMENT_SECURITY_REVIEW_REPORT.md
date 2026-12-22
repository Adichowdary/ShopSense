# ShopSense – Independent Payment Security Review Report

**Date:** 2026-12-22
**Reviewed Files:**
- `orders/models.py`
- `orders/payment_service.py`
- `orders/views.py`
- `orders/urls.py`
- `orders/services.py`
- `orders/migrations/0004_alter_payment_status.py`
- `tests/test_payment_integrity.py`

---

## 1. Webhook Security Review

- **Signing Algorithm & Format:** Uses `HMAC-SHA256` over `<timestamp>.<raw_payload_bytes>` (`compute_webhook_signature`) compared via `hmac.compare_digest` (`verify_webhook_signature`).
- **Raw Request Body:** `PaymentWebhookView.post` passes `request.body` (raw unparsed bytes) directly to `process_payment_webhook` before `json.loads(...)`.
- **Timestamp & Replay Protection:** Enforces `abs(now_ts - ts) <= 300` seconds (`WEBHOOK_REPLAY_WINDOW_SECONDS = 300`). Missing, non-integer, or expired timestamps raise `WebhookSignatureError` → HTTP `401`.
- **Malformed Payloads:** Invalid UTF-8/JSON, missing `event`/`order_number`/`payment_id`, invalid `Decimal` `amount`, unknown references, or currency/amount mismatches raise `ValidationError` → HTTP `400` without mutating DB state.
- **Finding `PAY-MED-01` [Medium] — No Persisted `event_id` Uniqueness Table:** Idempotency currently relies on `Payment.status` state checks (`COMPLETED` → `COMPLETED` no-op, `REFUNDED` → `REFUNDED` no-op) rather than a dedicated `PaymentWebhookEvent(event_id unique=True)` table. Adding a unique `event_id` table is recommended before real gateway integration.

---

## 2. Payment Provider Compatibility

- **Classification:** **Generic HMAC-SHA256 webhook framework awaiting provider integration.** No commercial payment gateway (e.g., Razorpay or Stripe) is integrated yet.
- **Finding `PAY-MED-02` [Medium] — Provider-Specific Header/Payload Adapter Needed Before Live Payments:** `X-Payment-Signature` / `X-Payment-Timestamp` over `<ts>.<body>` matches Stripe-style timestamped signing conceptually, but must be adapted to the chosen provider's exact header format (e.g., `Stripe-Signature: t=...,v1=...` or `X-Razorpay-Signature`) when a gateway is selected.

---

## 3. Refund Security Review

- **Provider Call vs. Local State:** `request_refund()` updates local state (`COMPLETED` → `REFUND_PENDING`) and writes `AuditLog`; it does **not** call an external payment provider API yet.
- **Duplicate & Unconfirmed Refund Prevention:**
  - `request_refund()` locks the `Payment` row (`select_for_update()`) and rejects `REFUND_PENDING`, `REFUNDED`, or non-`COMPLETED` payments.
  - `update_order_status(order, Order.Status.REFUNDED)` raises `ValidationError` if any payment is still `COMPLETED` or `REFUND_PENDING`. Only `refund.succeeded` webhook confirmation transitions `Payment` → `REFUNDED` and `Order` → `REFUNDED`.
- **Finding `PAY-MED-03` [Medium] — Partial Refund Amount Mismatch on Webhook:** `request_refund()` accepts `0 < refund_amount <= payment.amount`, but `process_payment_webhook` (`orders/payment_service.py:109`) strictly checks `if payment.amount != amount: raise ValidationError(...)`. A partial refund webhook would be rejected until partial refund tracking (e.g., `refunded_amount` field) is added.

---

## 4. COD Behavior Review

- **Checkout:** `Payment.Method.COD` creates `Payment.Status.PENDING` with `gateway_response={"mode": "cash_on_delivery"}` (not treated as an online `COMPLETED` payment).
- **Order Cancellation:** `update_order_status(..., CANCELLED)` updates `PENDING` payments to `FAILED` and restores inventory once.
- **Finding `PAY-MED-04` [Medium] — Missing COD Delivery-Collection Guard & Webhook Exclusion:**
  1. `process_payment_webhook` does not explicitly reject `payment.method == Payment.Method.COD` on `payment.succeeded`.
  2. When a COD order is marked `Order.Status.DELIVERED`, there is no separate admin/courier cash-collection step transitioning COD `Payment` from `PENDING` to `COMPLETED`.

---

## 5. Database, Concurrency & Migration Safety

- **Row Locking & Atomicity:**
  - `PlaceOrderView` locks `Cart` and `Inventory` rows (`select_for_update()`) inside `transaction.atomic()`.
  - `process_payment_webhook` locks `Payment` and `Order` rows (`select_for_update()`) inside `transaction.atomic()`, preventing concurrent `payment.succeeded` + `payment.failed` races from contradicting each other.
  - `request_refund` locks `Payment` (`select_for_update()`) inside `transaction.atomic()`.
  - `Payment.payment_id` is `unique=True`.
- **Finding `PAY-LOW-01` [Low] — `checkout_token` Remains Optional When Omitted (`orders/views.py:304`):** Cart row-locking prevents double-order for the same cart, though requiring `checkout_token` unconditionally is stricter.
- **Migration `0004_alter_payment_status.py`:** Safe `AlterField` updating `choices` on `Payment.status` (`max_length=20` unchanged; `REFUND_PENDING` is 14 chars). Preserves all existing payment rows with zero table rewrite/data loss on PostgreSQL and SQLite.

---

## 6. Regression Test Results

- **`tests/test_payment_integrity.py`, `tests/test_order_management.py`, `tests/test_phase6_integration.py`:** **`50 passed in 4.75s`**
- **`manage.py check`:** `System check identified no issues (0 silenced).`
- **`manage.py makemigrations --check --dry-run`:** `No changes detected`
- **Full Suite (`pytest tests/ --tb=short -q`):** **`399 passed in 18.74s`** (`0 failed`, `0 skipped`)

---

## 7. Final Conclusions

1. **Is payment handling safe?** **Yes for staging/COD/non-gateway operation** — online payments can no longer be falsely marked `COMPLETED` at checkout, and all state transitions are atomic and row-locked. (For real money, a commercial gateway integration is still required.)
2. **Is webhook verification production-ready?** **Yes as a generic HMAC-SHA256 framework** (raw-body verification, constant-time compare, `±300s` replay guard, amount/currency validation), with `PAY-MED-01` (`event_id` table) and `PAY-MED-02` (provider-specific adapter) recommended when a gateway is chosen.
3. **Is refund processing fully integrated?** **No — state-machine integrity is enforced (`COMPLETED` → `REFUND_PENDING` → `REFUNDED` only on webhook),** but `request_refund()` does not yet call a live provider refund API, and partial refunds (`PAY-MED-03`) need a `refunded_amount` field.
4. **Is COD behavior correct?** **Yes for checkout and cancellation** (`PENDING` at checkout, `FAILED` on cancel), with `PAY-MED-04` (blocking online webhooks for `COD` + adding explicit COD collection confirmation) noted as a medium enhancement.
5. **Is the implementation ready to commit?** **Yes** — all `399` tests pass, migration `0004` is non-destructive, zero critical/high security defects were found, and the changes strictly improve payment integrity over the previous `main` behavior.
