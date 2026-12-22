"""
Payment verification, webhook signature validation, and refund integrity services.

No external commercial payment gateway is currently configured; online payments
remain PENDING until verified by a signed provider webhook or verified backend service.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import logging
import time
from decimal import Decimal, InvalidOperation
from typing import Any, Dict, Optional

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from vendors.models import AuditLog
from .models import Order, Payment

logger = logging.getLogger('orders')

WEBHOOK_REPLAY_WINDOW_SECONDS = 300


class WebhookSignatureError(Exception):
    """Raised when webhook signature or replay timestamp is invalid."""


class PaymentProviderUnavailableError(Exception):
    """Raised when payment gateway/webhook secret is not configured."""


def _get_webhook_secret() -> str:
    secret = getattr(settings, 'PAYMENT_WEBHOOK_SECRET', '') or ''
    if not secret:
        raise PaymentProviderUnavailableError('Payment provider webhook secret is not configured.')
    return secret


def compute_webhook_signature(payload_bytes: bytes, timestamp: str, secret: str) -> str:
    """Compute HMAC-SHA256 signature over `<timestamp>.<payload>`."""
    signed_payload = f"{timestamp}.".encode('utf-8') + payload_bytes
    return hmac.new(secret.encode('utf-8'), signed_payload, hashlib.sha256).hexdigest()


def verify_webhook_signature(
    payload_bytes: bytes,
    signature_header: str,
    timestamp_header: str,
    secret: Optional[str] = None,
) -> None:
    """Verify HMAC-SHA256 webhook signature and reject expired/replayed timestamps."""
    active_secret = secret if secret is not None else _get_webhook_secret()
    if not signature_header or not timestamp_header:
        raise WebhookSignatureError('Missing webhook signature or timestamp.')

    try:
        ts = int(timestamp_header)
    except (TypeError, ValueError) as exc:
        raise WebhookSignatureError('Invalid webhook timestamp.') from exc

    now_ts = int(time.time())
    if abs(now_ts - ts) > WEBHOOK_REPLAY_WINDOW_SECONDS:
        raise WebhookSignatureError('Webhook timestamp expired or outside replay window.')

    expected = compute_webhook_signature(payload_bytes, str(ts), active_secret)
    if not hmac.compare_digest(expected, signature_header.strip()):
        raise WebhookSignatureError('Invalid webhook signature.')


def process_payment_webhook(
    payload_bytes: bytes,
    signature_header: str,
    timestamp_header: str,
) -> Dict[str, Any]:
    """
    Validate and idempotently process a signed payment/refund webhook event.

    Supported events:
    - payment.succeeded: PENDING/PROCESSING -> COMPLETED
    - payment.failed: PENDING/PROCESSING -> FAILED
    - refund.succeeded: REFUND_PENDING -> REFUNDED (also syncs Order.Status.REFUNDED)
    """
    verify_webhook_signature(payload_bytes, signature_header, timestamp_header)

    try:
        data = json.loads(payload_bytes.decode('utf-8'))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValidationError('Invalid JSON webhook payload.') from exc

    event_type = str(data.get('event') or '').strip()
    order_number = str(data.get('order_number') or '').strip()
    payment_id = str(data.get('payment_id') or '').strip()
    currency = str(data.get('currency') or '').strip().upper()
    raw_amount = data.get('amount')

    if not event_type or not order_number or not payment_id:
        raise ValidationError('Missing required event, order_number, or payment_id.')

    try:
        amount = Decimal(str(raw_amount))
    except (InvalidOperation, TypeError, ValueError) as exc:
        raise ValidationError('Invalid payment amount.') from exc

    with transaction.atomic():
        payment = (
            Payment.objects.select_for_update()
            .select_related('order')
            .filter(payment_id=payment_id, order__order_number=order_number)
            .first()
        )
        if not payment:
            raise ValidationError('Unknown order or payment reference.')

        if payment.amount != amount:
            raise ValidationError('Payment amount mismatch.')
        if payment.currency.upper() != currency:
            raise ValidationError('Payment currency mismatch.')

        order = Order.objects.select_for_update().get(pk=payment.order_id)
        now = timezone.now()

        if event_type == 'payment.succeeded':
            if payment.status == Payment.Status.COMPLETED:
                return {'status': 'idempotent_noop', 'payment_status': payment.status, 'order_number': order.order_number}
            if payment.status not in (Payment.Status.PENDING, Payment.Status.PROCESSING):
                raise ValidationError(f'Cannot complete payment from status {payment.status}.')
            payment.status = Payment.Status.COMPLETED
            payment.completed_at = now
            payment.gateway_response = {
                **(payment.gateway_response or {}),
                'last_event': event_type,
                'verified_at': now.isoformat(),
            }
            payment.save(update_fields=['status', 'completed_at', 'gateway_response'])
            return {'status': 'processed', 'payment_status': payment.status, 'order_number': order.order_number}

        if event_type == 'payment.failed':
            if payment.status == Payment.Status.FAILED:
                return {'status': 'idempotent_noop', 'payment_status': payment.status, 'order_number': order.order_number}
            if payment.status not in (Payment.Status.PENDING, Payment.Status.PROCESSING):
                raise ValidationError(f'Cannot fail payment from status {payment.status}.')
            payment.status = Payment.Status.FAILED
            payment.failure_reason = str(data.get('reason') or 'Payment verification failed.')[:500]
            payment.gateway_response = {
                **(payment.gateway_response or {}),
                'last_event': event_type,
                'failed_at': now.isoformat(),
            }
            payment.save(update_fields=['status', 'failure_reason', 'gateway_response'])
            return {'status': 'processed', 'payment_status': payment.status, 'order_number': order.order_number}

        if event_type == 'refund.succeeded':
            if payment.status == Payment.Status.REFUNDED:
                return {'status': 'idempotent_noop', 'payment_status': payment.status, 'order_number': order.order_number}
            if payment.status != Payment.Status.REFUND_PENDING:
                raise ValidationError(f'Cannot confirm refund from payment status {payment.status}.')
            payment.status = Payment.Status.REFUNDED
            payment.gateway_response = {
                **(payment.gateway_response or {}),
                'last_event': event_type,
                'refund_verified_at': now.isoformat(),
            }
            payment.save(update_fields=['status', 'gateway_response'])
            if order.status in (Order.Status.CANCELLED, Order.Status.DELIVERED):
                order.status = Order.Status.REFUNDED
                order.save(update_fields=['status', 'updated_at'])
            AuditLog.objects.create(
                user=None,
                action=AuditLog.ActionType.ORDER_REFUNDED,
                target_user=order.user,
                details={
                    'order_number': order.order_number,
                    'payment_id': payment.payment_id,
                    'amount': str(amount),
                    'currency': currency,
                },
            )
            return {'status': 'processed', 'payment_status': payment.status, 'order_number': order.order_number}

        raise ValidationError(f'Unsupported webhook event: {event_type}')


def request_refund(
    order: Order,
    amount: Optional[Decimal] = None,
    reason: str = '',
    performed_by=None,
) -> Payment:
    """
    Initiate a refund request (COMPLETED -> REFUND_PENDING).
    Never marks a refund REFUNDED until confirmed by the payment provider webhook.
    """
    with transaction.atomic():
        payment = (
            Payment.objects.select_for_update()
            .filter(order=order)
            .order_by('-created_at')
            .first()
        )
        if not payment:
            raise ValidationError('No payment record found for this order.')
        if payment.status == Payment.Status.REFUNDED:
            raise ValidationError('Payment has already been refunded.')
        if payment.status == Payment.Status.REFUND_PENDING:
            raise ValidationError('A refund request is already pending for this payment.')
        if payment.status != Payment.Status.COMPLETED:
            raise ValidationError(f'Only COMPLETED payments can be refunded (current: {payment.status}).')

        refund_amount = amount if amount is not None else payment.amount
        if refund_amount <= Decimal('0') or refund_amount > payment.amount:
            raise ValidationError('Invalid refund amount.')

        now = timezone.now()
        payment.status = Payment.Status.REFUND_PENDING
        payment.gateway_response = {
            **(payment.gateway_response or {}),
            'refund_requested_at': now.isoformat(),
            'refund_amount': str(refund_amount),
            'refund_reason': reason[:250],
        }
        payment.save(update_fields=['status', 'gateway_response'])

        AuditLog.objects.create(
            user=performed_by if (performed_by and performed_by.is_authenticated) else None,
            action=AuditLog.ActionType.ORDER_STATUS_CHANGED,
            target_user=order.user,
            details={
                'order_number': order.order_number,
                'payment_id': payment.payment_id,
                'action': 'refund_requested',
                'refund_amount': str(refund_amount),
                'reason': reason[:250],
            },
        )
        return payment
