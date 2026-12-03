"""
FastAPI Router: Forecasting Analytics API.
Provides demand predictions, model accuracy (WAPE), and automated replenishment suggestions.
"""

from datetime import date, timedelta
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from django.utils import timezone

from api.auth import require_admin_or_vendor
from api.schemas import (
    DemandForecastResponse,
    DailyDemandPrediction,
    ForecastAccuracyResponse,
    ReplenishmentSuggestion,
)
from catalog.models import Product
from inventory.models import ForecastModel, ForecastPrediction, ReplenishmentRequest
from inventory.services.forecast_services import ForecastService

router = APIRouter(prefix="/forecast", tags=["Forecasting Analytics"])


def _is_admin(user) -> bool:
    return hasattr(user, 'can_access_admin_dashboard') and user.can_access_admin_dashboard()


def _enforce_product_vendor_access(user, product: Product) -> None:
    if _is_admin(user):
        return
    vendor_profile = getattr(user, 'vendor_profile', None)
    if not vendor_profile or product.vendor_id != vendor_profile.id:
        raise HTTPException(status_code=403, detail="Forbidden: You cannot forecast another vendor's product.")


def _extract_model_accuracy(model: Optional[ForecastModel]) -> Optional[float]:
    if not model or not isinstance(model.metrics, dict):
        return None
    if model.metrics.get('accuracy') is not None:
        return round(float(model.metrics['accuracy']), 2)
    if model.metrics.get('wape') is not None:
        return round(max(0.0, 100.0 - float(model.metrics['wape'])), 2)
    return None


@router.get("/demand", response_model=DemandForecastResponse)
def get_demand_forecast(
    product_id: Optional[int] = Query(None, description="Product ID to forecast"),
    horizon_days: int = Query(14, ge=7, le=60),
    user=Depends(require_admin_or_vendor),
):
    """Retrieve chronological daily demand predictions for a specified product."""
    if product_id:
        product = Product.objects.filter(pk=product_id, status=Product.Status.ACTIVE).first()
        if not product:
            raise HTTPException(status_code=404, detail="Product not found or inactive")
        _enforce_product_vendor_access(user, product)
    else:
        qs = Product.objects.filter(status=Product.Status.ACTIVE)
        if not _is_admin(user):
            qs = qs.filter(vendor=getattr(user, 'vendor_profile', None))
        product = qs.first()
        if not product:
            raise HTTPException(status_code=404, detail="No active products found to forecast")

    # Retrieve existing active forecast model or train on demand
    model = ForecastModel.objects.filter(product=product, is_active=True).first()
    if not model:
        model = ForecastService.train_and_forecast_product(
            product=product,
            forecast_horizon_days=horizon_days,
        )

    pred_records = (
        ForecastPrediction.objects.filter(
            forecast_model=model,
            prediction_date__gte=timezone.now().date(),
        )
        .order_by('prediction_date')[:horizon_days]
    )

    daily_preds = [
        DailyDemandPrediction(
            date=p.prediction_date,
            predicted_demand=round(p.predicted_demand, 2),
            lower_bound=round(p.lower_bound, 2) if p.lower_bound is not None else None,
            upper_bound=round(p.upper_bound, 2) if p.upper_bound is not None else None,
            actual_demand=p.actual_demand,
        )
        for p in pred_records
    ]

    accuracy = _extract_model_accuracy(model)

    return DemandForecastResponse(
        product_id=product.id,
        sku=product.sku,
        product_name=product.name,
        horizon_days=horizon_days,
        accuracy_percentage=accuracy,
        predictions=daily_preds,
    )


@router.get("/accuracy", response_model=ForecastAccuracyResponse)
def get_forecast_accuracy(user=Depends(require_admin_or_vendor)):
    """Retrieve aggregate forecast accuracy and WAPE error rates across active models."""
    models = ForecastModel.objects.filter(is_active=True).order_by('-created_at')
    if not _is_admin(user):
        models = models.filter(product__vendor=getattr(user, 'vendor_profile', None))
    if not models.exists():
        return ForecastAccuracyResponse(
            model_version="unavailable",
            overall_accuracy=None,
            wape=None,
            evaluated_products_count=0,
            cutoff_date=None,
        )

    accuracies = [acc for m in models if (acc := _extract_model_accuracy(m)) is not None]
    wapes = [
        float(m.metrics['wape'])
        for m in models
        if isinstance(m.metrics, dict) and m.metrics.get('wape') is not None
    ]
    avg_accuracy = round(sum(accuracies) / len(accuracies), 2) if accuracies else None
    avg_wape = round(sum(wapes) / len(wapes), 2) if wapes else None

    latest = models.first()
    return ForecastAccuracyResponse(
        model_version=latest.version if latest else "unavailable",
        overall_accuracy=avg_accuracy,
        wape=avg_wape,
        evaluated_products_count=models.count(),
        cutoff_date=latest.training_cutoff if latest else None,
    )


@router.get("/replenishment", response_model=List[ReplenishmentSuggestion])
def get_replenishment_suggestions(
    limit: int = Query(20, ge=1, le=100),
    user=Depends(require_admin_or_vendor),
):
    """Retrieve automated inventory replenishment suggestions based on reorder points."""
    reqs = ReplenishmentRequest.objects.filter(status=ReplenishmentRequest.Status.SUGGESTED)
    if not _is_admin(user):
        reqs = reqs.filter(product__vendor=getattr(user, 'vendor_profile', None))
    reqs = reqs.select_related('product', 'warehouse').order_by('-created_at')[:limit]

    results = []
    for r in reqs:
        results.append(
            ReplenishmentSuggestion(
                product_id=r.product.id,
                sku=r.product.sku,
                product_name=r.product.name,
                warehouse=r.warehouse.name if r.warehouse else "Main Distribution Center",
                current_stock=r.observed_stock,
                reorder_point=r.reorder_point,
                suggested_order_quantity=r.suggested_quantity,
            )
        )
    return results


@router.get("/{sku}", response_model=DemandForecastResponse)
def get_demand_forecast_by_sku(
    sku: str,
    horizon_days: int = Query(14, ge=7, le=60),
    user=Depends(require_admin_or_vendor),
):
    """Retrieve demand forecast by product SKU with fallback to active catalog."""
    qs = Product.objects.filter(status=Product.Status.ACTIVE)
    if not _is_admin(user):
        qs = qs.filter(vendor=getattr(user, 'vendor_profile', None))
    product = qs.filter(sku__iexact=sku).first() or qs.first()
    if not product:
        raise HTTPException(status_code=404, detail="No active products found to forecast")

    model = ForecastModel.objects.filter(product=product, is_active=True).first()
    if not model:
        model = ForecastService.train_and_forecast_product(
            product=product,
            forecast_horizon_days=horizon_days,
        )

    pred_records = (
        ForecastPrediction.objects.filter(
            forecast_model=model,
            prediction_date__gte=timezone.now().date(),
        )
        .order_by('prediction_date')[:horizon_days]
    )

    daily_preds = [
        DailyDemandPrediction(
            date=p.prediction_date,
            predicted_demand=p.predicted_demand,
            lower_bound=p.lower_bound,
            upper_bound=p.upper_bound,
            actual_demand=p.actual_demand,
        )
        for p in pred_records
    ]

    accuracy = _extract_model_accuracy(model)

    return DemandForecastResponse(
        product_id=product.id,
        sku=product.sku,
        product_name=product.name,
        horizon_days=horizon_days,
        accuracy_percentage=accuracy,
        predictions=daily_preds,
    )
