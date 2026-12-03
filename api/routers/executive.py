"""
FastAPI Router: Executive KPI Analytics API.
Provides unified C-level marketplace KPIs, MoM growth, top performers,
customer acquisition rate, inventory health, and forecast accuracy summary.
"""

from datetime import timedelta
from typing import Any, Dict, List

from django.contrib.auth import get_user_model
from django.db.models import Count, F, Q, Sum
from django.utils import timezone
from fastapi import APIRouter, Depends

from api.auth import require_admin
from catalog.models import Inventory, Product
from inventory.models import ForecastModel
from inventory.services.bi_services import RevenueAnalyticsService
from orders.models import Order, OrderItem

router = APIRouter(prefix="/executive", tags=["Executive Analytics"])
User = get_user_model()


@router.get("/kpis")
def get_executive_kpis(user=Depends(require_admin)) -> Dict[str, Any]:
    """Retrieve unified executive KPIs across revenue, growth, products, vendors, inventory, and forecasting."""
    kpis = RevenueAnalyticsService.get_kpis()
    growth = RevenueAnalyticsService.get_growth_metrics()

    qualifying = RevenueAnalyticsService.QUALIFIED_STATUSES

    # Top 5 products by revenue
    top_products_qs = (
        OrderItem.objects.filter(order__status__in=qualifying, product__isnull=False)
        .values("product_id", "product__name", "product__sku")
        .annotate(
            revenue=Sum("total_price"),
            units_sold=Sum("quantity"),
        )
        .order_by("-revenue")[:5]
    )
    top_products: List[Dict[str, Any]] = [
        {
            "product_id": p["product_id"],
            "name": p["product__name"],
            "sku": p["product__sku"],
            "revenue": float(p["revenue"] or 0.0),
            "units_sold": int(p["units_sold"] or 0),
        }
        for p in top_products_qs
    ]

    # Top 5 vendors by revenue
    top_vendors_qs = (
        OrderItem.objects.filter(order__status__in=qualifying, vendor__isnull=False)
        .values("vendor_id", "vendor__business_name", "vendor__vendor_id")
        .annotate(
            revenue=Sum("total_price"),
            orders=Count("order", distinct=True),
            units_sold=Sum("quantity"),
        )
        .order_by("-revenue")[:5]
    )
    top_vendors: List[Dict[str, Any]] = [
        {
            "vendor_pk": v["vendor_id"],
            "vendor_code": v["vendor__vendor_id"],
            "business_name": v["vendor__business_name"],
            "revenue": float(v["revenue"] or 0.0),
            "orders": int(v["orders"] or 0),
            "units_sold": int(v["units_sold"] or 0),
        }
        for v in top_vendors_qs
    ]

    # Customer acquisition rate (new customers in last 30 days / total active customers)
    now = timezone.now()
    total_customers = User.objects.filter(role=User.Role.CUSTOMER, is_active=True).count()
    new_customers_30d = User.objects.filter(
        role=User.Role.CUSTOMER,
        is_active=True,
        date_joined__gte=now - timedelta(days=30),
    ).count()
    acquisition_rate = round((new_customers_30d / total_customers * 100.0), 2) if total_customers > 0 else 0.0

    # Inventory health summary
    inv_qs = Inventory.objects.select_related("product").filter(product__status=Product.Status.ACTIVE)
    total_skus = inv_qs.count()
    out_of_stock = inv_qs.filter(quantity__lte=0).count()
    low_stock = inv_qs.filter(quantity__gt=0, quantity__lte=F("low_stock_threshold")).count()
    healthy_stock = max(0, total_skus - out_of_stock - low_stock)

    # Forecast accuracy summary (genuine evaluation only, never fabricated fallback)
    latest_forecast = ForecastModel.objects.filter(is_active=True).order_by("-created_at").first()
    raw_accuracy = kpis.get("forecast_accuracy")
    forecast_summary = {
        "model_type": latest_forecast.model_type if latest_forecast else None,
        "version": latest_forecast.version if latest_forecast else None,
        "accuracy_percent": float(raw_accuracy) if raw_accuracy is not None else None,
        "status": "measured" if raw_accuracy is not None else "unavailable",
    }

    return {
        "currency": "INR",
        "total_revenue": float(kpis["total_revenue"]),
        "total_orders": kpis["total_orders"],
        "average_order_value": float(kpis["average_order_value"]),
        "growth": {
            "revenue_growth_percent": growth.get("revenue_growth_percent", 0.0),
            "orders_growth_percent": growth.get("orders_growth_percent", 0.0),
            "current_period_revenue": float(growth.get("current_period_revenue", 0.0)),
            "previous_period_revenue": float(growth.get("previous_period_revenue", 0.0)),
        },
        "top_5_products": top_products,
        "top_5_vendors": top_vendors,
        "customer_acquisition": {
            "total_customers": total_customers,
            "new_customers_30d": new_customers_30d,
            "acquisition_rate_percent": acquisition_rate,
        },
        "inventory_health": {
            "total_active_skus": total_skus,
            "healthy_skus": healthy_stock,
            "low_stock_skus": low_stock,
            "out_of_stock_skus": out_of_stock,
            "inventory_value_inr": float(kpis["inventory_value"]),
        },
        "forecast_accuracy": forecast_summary,
    }
