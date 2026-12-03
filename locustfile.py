"""
Locust Performance and Load Testing Suite for ShopSense Analytics APIs.
Uses Phase 2 signed-token authentication (POST /api/v1/auth/token) with
environment-configured benchmark credentials — never raw email impersonation.

Separate user personas:
- AdminUser (weight 2): Executive KPIs, revenue, customer intelligence, benchmarking
- VendorUser (weight 2): Vendor summary, products, inventory, demand forecast
- CustomerUser (weight 1): Popular recommendations, health check
"""

import os
from locust import HttpUser, between, task


def _authenticate(client, email_env: str, password_env: str) -> dict:
    email = os.environ.get(email_env, "")
    password = os.environ.get(password_env, "")
    if not email or not password:
        return {"Accept": "application/json"}

    resp = client.post(
        "/api/v1/auth/token",
        json={"email": email, "password": password},
        name="POST /api/v1/auth/token",
    )
    if resp.status_code == 200:
        token = resp.json().get("access_token", "")
        return {
            "Authorization": f"Bearer {token}",
            "Accept": "application/json",
        }
    return {"Accept": "application/json"}


class AdminAnalyticsUser(HttpUser):
    """Simulates Admin BI & Executive analytics traffic."""

    weight = 2
    wait_time = between(0.1, 0.4)

    def on_start(self):
        self.headers = _authenticate(self.client, "LOCUST_ADMIN_EMAIL", "LOCUST_ADMIN_PASSWORD")

    @task(3)
    def executive_kpis(self):
        self.client.get("/api/v1/analytics/executive/kpis", headers=self.headers, name="GET /executive/kpis")

    @task(3)
    def daily_revenue(self):
        self.client.get("/api/v1/analytics/revenue/daily?days=30", headers=self.headers, name="GET /revenue/daily")

    @task(2)
    def monthly_revenue(self):
        self.client.get("/api/v1/analytics/revenue/monthly?months_in_days=180", headers=self.headers, name="GET /revenue/monthly")

    @task(2)
    def customer_segments(self):
        self.client.get("/api/v1/analytics/customers/segments", headers=self.headers, name="GET /customers/segments")

    @task(2)
    def marketplace_benchmarking(self):
        self.client.get("/api/v1/analytics/benchmarking/marketplace", headers=self.headers, name="GET /benchmarking/marketplace")


class VendorAnalyticsUser(HttpUser):
    """Simulates Vendor dashboard & inventory analytics traffic."""

    weight = 2
    wait_time = between(0.1, 0.4)

    def on_start(self):
        self.headers = _authenticate(self.client, "LOCUST_VENDOR_EMAIL", "LOCUST_VENDOR_PASSWORD")

    @task(3)
    def vendor_summary(self):
        self.client.get("/api/v1/analytics/vendor/summary", headers=self.headers, name="GET /vendor/summary")

    @task(3)
    def vendor_inventory(self):
        self.client.get("/api/v1/analytics/vendor/inventory", headers=self.headers, name="GET /vendor/inventory")

    @task(2)
    def vendor_products(self):
        self.client.get("/api/v1/analytics/vendor/products?limit=20", headers=self.headers, name="GET /vendor/products")

    @task(1)
    def forecast_accuracy(self):
        self.client.get("/api/v1/analytics/forecast/accuracy", headers=self.headers, name="GET /forecast/accuracy")


class CustomerRecommendationUser(HttpUser):
    """Simulates authenticated customer recommendation & health traffic."""

    weight = 1
    wait_time = between(0.1, 0.5)

    def on_start(self):
        self.headers = _authenticate(self.client, "LOCUST_CUSTOMER_EMAIL", "LOCUST_CUSTOMER_PASSWORD")

    @task(3)
    def popular_recommendations(self):
        self.client.get("/api/v1/analytics/recommendations/popular?limit=5", headers=self.headers, name="GET /recommendations/popular")

    @task(1)
    def api_health(self):
        self.client.get("/api/health", name="GET /api/health")
