"""
Analytics Data Quality & Integrity Validation Module for ShopSense.
Validates revenue consistency, inventory integrity, forecast accuracy,
customer segmentation, recommendation coverage, and order-item totals.
"""

from dataclasses import asdict, dataclass
from datetime import datetime, timezone as dt_timezone
from decimal import Decimal
from typing import Any, Dict, List

from django.db.models import F, Sum

from catalog.models import Product
from inventory.models import (
    CustomerSegmentAssignment,
    ForecastPrediction,
    RecommendationCandidate,
    WarehouseStock,
)
from inventory.services.bi_services import RevenueAnalyticsService
from orders.models import Order


@dataclass
class ValidationResult:
    """Structured result for a single analytics validation check."""

    check_name: str
    status: str  # PASS | FAIL | WARNING
    details: Dict[str, Any]
    timestamp: str


def _now_iso() -> str:
    return datetime.now(dt_timezone.utc).isoformat()


def check_revenue_consistency() -> Dict[str, Any]:
    """Verify sum of qualified order totals matches RevenueAnalyticsService KPIs."""
    kpis = RevenueAnalyticsService.get_kpis()
    kpi_revenue = Decimal(str(kpis.get("total_revenue", "0.00")))

    db_agg = Order.objects.filter(
        status__in=RevenueAnalyticsService.QUALIFIED_STATUSES
    ).aggregate(total_sum=Sum("total"))
    db_revenue = Decimal(str(db_agg["total_sum"] or "0.00"))

    diff = abs(kpi_revenue - db_revenue)
    passed = diff <= Decimal("0.01")

    return asdict(
        ValidationResult(
            check_name="revenue_consistency",
            status="PASS" if passed else "FAIL",
            details={
                "kpi_revenue": float(kpi_revenue),
                "db_revenue": float(db_revenue),
                "difference": float(diff),
                "currency": "INR",
            },
            timestamp=_now_iso(),
        )
    )


def check_inventory_integrity() -> Dict[str, Any]:
    """Verify warehouse stock >= 0 and available = max(0, on_hand - reserved - damaged)."""
    negative_stocks = WarehouseStock.objects.filter(quantity__lt=0).count()
    negative_reserved = WarehouseStock.objects.filter(reserved_quantity__lt=0).count()
    negative_damaged = WarehouseStock.objects.filter(damaged_quantity__lt=0).count()

    mismatch_count = 0
    total_checked = 0
    for ws in WarehouseStock.objects.all().iterator():
        total_checked += 1
        expected_avail = max(0, ws.quantity - ws.reserved_quantity - ws.damaged_quantity)
        if ws.available_quantity != expected_avail:
            mismatch_count += 1

    total_issues = negative_stocks + negative_reserved + negative_damaged + mismatch_count
    status = "PASS" if total_issues == 0 else "FAIL"

    return asdict(
        ValidationResult(
            check_name="inventory_integrity",
            status=status,
            details={
                "total_warehouse_stock_records": total_checked,
                "negative_quantity_count": negative_stocks,
                "negative_reserved_count": negative_reserved,
                "negative_damaged_count": negative_damaged,
                "available_formula_mismatches": mismatch_count,
            },
            timestamp=_now_iso(),
        )
    )


def check_forecast_accuracy() -> Dict[str, Any]:
    """Compare ForecastPrediction.predicted_demand vs actual_demand where actuals exist."""
    evaluated = ForecastPrediction.objects.filter(actual_demand__isnull=False)
    count = evaluated.count()

    if count == 0:
        return asdict(
            ValidationResult(
                check_name="forecast_accuracy",
                status="WARNING",
                details={
                    "evaluated_predictions": 0,
                    "message": "No actual_demand records populated yet for comparison.",
                },
                timestamp=_now_iso(),
            )
        )

    total_abs_err = 0.0
    total_actual = 0.0
    for pred in evaluated.iterator():
        actual = float(pred.actual_demand or 0.0)
        predicted = float(pred.predicted_demand or 0.0)
        total_abs_err += abs(actual - predicted)
        total_actual += actual

    wape = (total_abs_err / total_actual * 100.0) if total_actual > 0 else 0.0
    accuracy = max(0.0, 100.0 - wape)
    status = "PASS" if accuracy >= 70.0 else "WARNING"

    return asdict(
        ValidationResult(
            check_name="forecast_accuracy",
            status=status,
            details={
                "evaluated_predictions": count,
                "wape_percent": round(wape, 2),
                "accuracy_percent": round(accuracy, 2),
            },
            timestamp=_now_iso(),
        )
    )


def check_customer_segmentation() -> Dict[str, Any]:
    """Verify all assigned segments exist and there are no orphaned assignments."""
    total_assignments = CustomerSegmentAssignment.objects.count()
    orphaned = CustomerSegmentAssignment.objects.filter(
        segment__isnull=True
    ).count() + CustomerSegmentAssignment.objects.filter(user__isnull=True).count()
    inactive_segment_assignments = CustomerSegmentAssignment.objects.filter(
        segment__is_active=False
    ).count()

    if orphaned > 0:
        status = "FAIL"
    elif total_assignments == 0 or inactive_segment_assignments > 0:
        status = "WARNING"
    else:
        status = "PASS"

    return asdict(
        ValidationResult(
            check_name="customer_segmentation",
            status=status,
            details={
                "total_assignments": total_assignments,
                "orphaned_assignments": orphaned,
                "inactive_segment_assignments": inactive_segment_assignments,
            },
            timestamp=_now_iso(),
        )
    )


def check_recommendation_coverage() -> Dict[str, Any]:
    """Check percentage of active products covered by recommendation candidates."""
    active_products = Product.objects.filter(status=Product.Status.ACTIVE).count()
    covered_products = (
        RecommendationCandidate.objects.filter(product__status=Product.Status.ACTIVE)
        .values("product_id")
        .distinct()
        .count()
    )

    if active_products == 0:
        return asdict(
            ValidationResult(
                check_name="recommendation_coverage",
                status="WARNING",
                details={
                    "active_products": 0,
                    "covered_products": 0,
                    "coverage_percent": 0.0,
                },
                timestamp=_now_iso(),
            )
        )

    coverage_pct = round((covered_products / active_products) * 100.0, 2)
    status = "PASS" if coverage_pct > 0 else "WARNING"

    return asdict(
        ValidationResult(
            check_name="recommendation_coverage",
            status=status,
            details={
                "active_products": active_products,
                "covered_products": covered_products,
                "coverage_percent": coverage_pct,
            },
            timestamp=_now_iso(),
        )
    )


def check_order_item_consistency() -> Dict[str, Any]:
    """Verify order.total matches sum(order_item.total_price) + shipping + tax - discount."""
    orders = Order.objects.prefetch_related("items").all()
    total_orders = 0
    mismatches: List[Dict[str, Any]] = []

    for order in orders.iterator(chunk_size=1000):
        total_orders += 1
        items_sum = sum((item.total_price for item in order.items.all()), Decimal("0.00"))
        expected_total = items_sum + order.shipping_cost + order.tax_amount - order.discount_amount
        if abs(order.total - expected_total) > Decimal("0.02"):
            mismatches.append(
                {
                    "order_number": order.order_number,
                    "stored_total": float(order.total),
                    "expected_total": float(expected_total),
                }
            )

    status = "PASS" if len(mismatches) == 0 else "FAIL"
    return asdict(
        ValidationResult(
            check_name="order_item_consistency",
            status=status,
            details={
                "total_orders_checked": total_orders,
                "mismatch_count": len(mismatches),
                "sample_mismatches": mismatches[:10],
            },
            timestamp=_now_iso(),
        )
    )


def run_all_validations() -> Dict[str, Any]:
    """Run all analytics data quality checks and return consolidated summary."""
    checks = [
        check_revenue_consistency(),
        check_inventory_integrity(),
        check_forecast_accuracy(),
        check_customer_segmentation(),
        check_recommendation_coverage(),
        check_order_item_consistency(),
    ]
    has_fail = any(c["status"] == "FAIL" for c in checks)
    has_warn = any(c["status"] == "WARNING" for c in checks)
    overall = "FAIL" if has_fail else ("WARNING" if has_warn else "PASS")

    return {
        "overall_status": overall,
        "timestamp": _now_iso(),
        "checks_count": len(checks),
        "checks": checks,
    }
