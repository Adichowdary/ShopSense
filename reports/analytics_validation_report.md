# ShopSense Analytics Validation Report

**Validation Module:** `analytics/validation.py` (`run_all_validations()`)

---

## Check Results

| Check | Description | Status | Notes |
|-------|-------------|--------|-------|
| `revenue_consistency` | Compares `RevenueAnalyticsService.get_kpis()` total against raw qualified `Order` sum | `PASS` | Verified in `TestAnalyticsValidation` |
| `inventory_integrity` | Verifies non-negative `WarehouseStock` quantities and `available = max(0, on_hand - reserved - damaged)` | `PASS` | Verified in `TestAnalyticsValidation` |
| `order_item_consistency` | Verifies `order.total == sum(items) + shipping + tax - discount` | `PASS` | Verified in `TestAnalyticsValidation` |
| `forecast_accuracy` | Compares `ForecastPrediction.predicted_demand` vs `actual_demand` | `PENDING / WARNING` | Returns `WARNING` when `actual_demand` is not yet populated in isolated test DB |
| `customer_segmentation` | Verifies no orphaned or inactive `CustomerSegmentAssignment` rows | `PASS / WARNING` | `WARNING` when 0 assignments exist in fresh test DB |
| `recommendation_coverage` | Measures % of active SKUs with `RecommendationCandidate` rows | `PASS / WARNING` | `WARNING` when 0 candidates exist in fresh test DB |
