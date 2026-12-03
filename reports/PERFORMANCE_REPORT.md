# ShopSense Performance & Scalability Report (Phase 5)

**Environment:** Local Windows 11 (`win32`), Python `3.14.3`, Django `5.2.18`, FastAPI (`uvicorn --workers 1`), SQLite (`data/synthetic_test.sqlite3` & `test_db.sqlite3`).  
> **Scope Note:** All benchmarks below are **local isolated measurements**. Cloud production latencies on Render Free Tier (512 MB RAM, Neon Postgres over TLS, Upstash Redis over TLS) will differ due to network round-trips and cold-start spin-down.

---

## 1. 100,000+ Synthetic Transaction Benchmark (Isolated)

Generated via `data/generate_large_dataset.py --orders 100000 --seed 42` into isolated `data/synthetic_test.sqlite3` (production/Supabase/Neon databases untouched):

- **Vendors:** `50` | **Products:** `500` | **Categories:** `10` | **Customers:** `2,000`
- **Orders:** `100,000` (`95,029` non-cancelled, `4,971` cancelled)
- **OrderItems:** `100,000` | **Payments:** `100,000`
- **Non-Cancelled Revenue:** `₹4,968,516,830.00` (AOV: `₹52,284.22`)
- **Dataset Generation Time:** `49.18s` total (`0.43s` setup + `46.56s` bulk order creation at **`2,147.54 orders/sec`**)

### Analytics Processing on 100,000 Transactions (`scratch/bench_100k.py`)

| Operation | SQL Queries | Time (ms) | Peak Python Memory (MB) |
|---|---:|---:|---:|
| `RevenueAnalyticsService.get_kpis` (uncached) | `6` | `623.68` | `0.12` |
| `RevenueAnalyticsService.get_growth_metrics` | `2` | `6,059.67` | `0.15` |
| `RevenueAnalyticsService.get_marketplace_performance` | `2` | `1,616.24` | `0.03` |
| `RevenueAnalyticsService.get_revenue_timeseries(30d)` | `1` | `2,863.61` | `0.04` |
| `CustomerIntelligenceService.get_customer_metrics` | `8` | `1,346.25` | `0.16` |
| `InventoryIntelligenceService.get_inventory_kpis` | `7` | `84.94` | `0.11` |
| `RecommendationService.get_popular_products(10)` | `2` | `1,008.86` | `0.07` |
| `RecommendationService.get_co_purchased_products(6)` | `1` | `9.51` | `0.03` |
| `ForecastService.train_and_forecast_product(14d)` | `9` | `27.14` | `0.10` |

---

## 2. Phase 3 Query & Caching Optimizations (Before vs. After)

| Optimization | Before | After | Impact |
|---|---|---|---|
| `RecommendationService.get_popular_products(10)` | `11` queries (`7.82 ms`) | `2` queries (`5.32 ms`) | **-81.8% DB queries** via `in_bulk` + `select_related` |
| `RecommendationService.get_personalized_recommendations(8)` | `11` queries (`6.66 ms`) | `3` queries (`3.48 ms`) | **-72.7% DB queries** |
| `RevenueAnalyticsService.get_kpis()` | `6` queries uncached | `0` queries on cache hit | **100% DB offload** within TTL |
| `get_vendor_inventory_summary` | Loaded all `Product` rows in Python | Single SQL `aggregate()` | Constant memory |

---

## 3. Progressive Headless Locust Load Tests (`locustfile.py`)

Executed against isolated local Uvicorn (`127.0.0.1:8011`, `--workers 1`, `config.settings_test`) using Phase 2 signed-token auth (`POST /api/v1/auth/token`) across `AdminAnalyticsUser`, `VendorAnalyticsUser`, and `CustomerRecommendationUser` personas (`15s` per stage):

| Stage | Users | Spawn/s | Total Requests | Failures | RPS | Avg (ms) | Median (ms) | P95 (ms) | P99 (ms) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **Stage 1** | `50` | `10` | `1,748` | `0` (`0.00%`) | `133.93` | `60.0` | `40` | **`180`** | `270` |
| **Stage 2** | `100` | `20` | `2,122` | `0` (`0.00%`) | `151.26` | `312.8` | `330` | `610` | `780` |
| **Stage 3** | `250` | `50` | `2,184` | `0` (`0.00%`) | `155.01` | `1,074.5` | `1,300` | `1,700` | `1,900` |
| **Stage 4** | `500` | — | *Skipped* | — | — | — | — | — | — |

- **Stage 1 SLA Check (`<= 300 ms` P95):** Passed at **`180 ms` P95** (`0.00%` errors).
- **Slowest Endpoint Across All Stages:** `GET /api/v1/analytics/customers/segments` (`123 ms` avg at 50u; `638 ms` avg at 100u; `1,482 ms` avg at 250u).
- **Stage 4 (`500` users):** Intentionally skipped to avoid saturating the single-worker local SQLite host, which already plateaued at ~`155 req/s` under `100–250` users.

---

## 4. Identified Bottlenecks & Remaining Limitations
1. **`get_growth_metrics` on 100k rows (`6.06s`):** Full date-range scan across `orders_order` without a dedicated composite index on `(status, created_at)` in SQLite.
2. **Single-Worker Uvicorn Ceiling (~`155 req/s`):** Running 1 Uvicorn worker (required on Render Free 512 MB RAM) queues concurrent CPU-bound Pandas/ORM aggregations above ~50 concurrent users.
3. **Cache TTL Strategy:** `RevenueAnalyticsService.get_kpis()` caches for up to `300s` (configurable via `ANALYTICS_CACHE_TTL`), so dashboard KPIs trade up to 5 minutes of eventual consistency for zero-query reads.
