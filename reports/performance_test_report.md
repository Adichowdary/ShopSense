# ShopSense Performance Test Report

**Load Testing Tool:** Locust (`locustfile.py`)  
**Target SLA:** `P95 <= 300ms`

---

## 1. Synthetic Dataset Benchmark (Executed)

Executed `data/generate_large_dataset.py --orders 100000 --seed 42` against isolated `data/synthetic_test.sqlite3`:
- **Vendors:** 50 | **Products:** 500 | **Customers:** 2,000
- **Orders / OrderItems / Payments:** 100,000 each
- **Non-Cancelled Revenue:** `₹4,968,516,830.00`
- **Setup Time:** `0.42s`
- **Orders Generation Time:** `37.00s` (`2,702.86 orders/sec`)
- **Total Time:** `39.13s`

---

## 2. Live HTTP Load Testing (Locust)

**Status:** `PENDING` (requires running Django/FastAPI server + Locust execution against live target)

### Configured Locust Endpoints (`locustfile.py`)
1. `GET /api/v1/analytics/revenue/daily?days=30` (weight 3)
2. `GET /api/v1/analytics/revenue/monthly?months=6` (weight 3)
3. `GET /api/v1/analytics/vendor/summary` (weight 2)
4. `GET /api/v1/analytics/customers/segments` (weight 2)
5. `GET /api/v1/analytics/recommendations/popular?limit=5` (weight 2)
6. `GET /api/v1/analytics/benchmarking/marketplace` (weight 2)
7. `GET /api/v1/analytics/forecast/SW-PRO-01?horizon_days=30` (weight 1)

### Execution Commands (50, 100, 250 Users)
```powershell
uvicorn api.main:app --host 127.0.0.1 --port 8001 --workers 2
locust -f locustfile.py --headless -u 50 -r 10 -t 1m --host http://127.0.0.1:8001
locust -f locustfile.py --headless -u 100 -r 20 -t 1m --host http://127.0.0.1:8001
locust -f locustfile.py --headless -u 250 -r 25 -t 1m --host http://127.0.0.1:8001
```
