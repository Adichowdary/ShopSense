# ShopSense Analytics & ML Model Documentation

---

## 1. Demand Forecasting (`inventory/services/forecast_services.py`)

- **Algorithm:** Holt-Winters Exponential Smoothing / Time-Series Forecasting.
- **Models:** `ForecastModel` (stores `model_type`, `version`, `training_cutoff`, `forecast_horizon_days`, `metrics`, `parameters`) and `ForecastPrediction` (daily `predicted_demand`, `lower_bound`, `upper_bound`, `actual_demand`).
- **Evaluation Metric:** WAPE (Weighted Absolute Percentage Error) and `accuracy = max(0, 100 - WAPE)`.
- **Tracking:** Logged via `inventory/services/mlflow_services.py` to MLflow (`mlruns/`).
- **Management Command:** `python manage.py train_demand_forecasts`

---

## 2. Customer RFM Segmentation (`inventory/services/customer_services.py`)

- **Dimensions:**
  - **Recency (`recency_days`):** Days since the customer's most recent qualified order.
  - **Frequency (`frequency`):** Total count of qualified orders placed.
  - **Monetary (`monetary_value`):** Cumulative spend in **INR (`₹`)**.
- **Derived KPIs:** Customer Lifetime Value (CLV), Repeat Purchase Rate, Average Spend.
- **Models:** `CustomerSegment` and `CustomerSegmentAssignment`.
- **Management Command:** `python manage.py update_customer_segments`

---

## 3. Product Recommendation Engine (`inventory/services/recommendation_services.py`)

Four recommendation strategies stored in `RecommendationCandidate`:
1. `POPULAR` – Global best-sellers by units sold and revenue.
2. `CATEGORY` – Top-performing items within the target product's category.
3. `CO_PURCHASE` – Frequently bought together based on shared `Order` baskets.
4. `PERSONALIZED` – Tailored to individual customer order history.

- **Evaluation (`RecommendationEvaluation`):** Tracks `precision_at_k` (default `k=5`) and `coverage_percentage` across active catalog SKUs.

---

## 4. Revenue & Inventory Intelligence (`inventory/services/bi_services.py`, `turnover_services.py`)

- **Qualified Order Statuses:** `CONFIRMED`, `PROCESSING`, `SHIPPED`, `DELIVERED` (excludes `PENDING`, `CANCELLED`, `REFUNDED`).
- **KPIs:** Total Revenue (INR), Total Orders, Average Order Value (AOV), Retail Inventory Valuation (`sum(price * quantity)`), Month-over-Month Growth %.
- **Inventory Turnover:** Evaluates stock velocity, days of inventory on hand, low-stock alerts (`LowStockAlert`), and automated replenishment suggestions (`ReplenishmentRequest`).

---

## 5. Automated Data Quality Validation (`analytics/validation.py`)

`run_all_validations()` executes 6 programmatic integrity checks:
1. `revenue_consistency` – Compares `RevenueAnalyticsService.get_kpis()` against raw `Order` sum.
2. `inventory_integrity` – Verifies non-negative `WarehouseStock` quantities and `available = max(0, quantity - reserved - damaged)`.
3. `forecast_accuracy` – Compares `predicted_demand` vs `actual_demand` when actuals exist.
4. `customer_segmentation` – Checks for orphaned or inactive segment assignments.
5. `recommendation_coverage` – Measures percentage of active SKUs with recommendations.
6. `order_item_consistency` – Verifies `order.total == sum(items.total_price) + shipping + tax - discount`.
