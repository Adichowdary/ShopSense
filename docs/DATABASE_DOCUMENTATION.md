# ShopSense Database Documentation

**Primary Engine (Production):** PostgreSQL 16 (Supabase)  
**Test / Local Dev Engine:** SQLite (`test_db.sqlite3`)  
**Default Currency:** `INR`

---

## 1. Entity-Relationship Diagram

```mermaid
erDiagram
    User ||--o| VendorProfile : "owns"
    User ||--o| Cart : "has"
    User ||--o{ Address : "saves"
    User ||--o{ Order : "places"
    User ||--o{ CustomerSegmentAssignment : "assigned"
    VendorProfile ||--o{ Product : "lists"
    Category ||--o{ Product : "categorizes"
    Product ||--o{ ProductImage : "has"
    Product ||--|| Inventory : "tracks"
    Product ||--o{ WarehouseStock : "stored_in"
    Warehouse ||--o{ WarehouseStock : "holds"
    Order ||--o{ OrderItem : "contains"
    Order ||--o{ Payment : "paid_via"
    CustomerSegment ||--o{ CustomerSegmentAssignment : "groups"
    ForecastModel ||--o{ ForecastPrediction : "produces"
    Product ||--o{ ForecastPrediction : "forecasted_for"
```

---

## 2. Core Models & Schemas

### 2.1 `accounts.User`
- **Auth:** `USERNAME_FIELD = 'email'` (normalized lowercase), `REQUIRED_FIELDS = ['first_name', 'last_name']`
- **Fields:** `email` (unique, indexed), `role` (`ADMIN`, `VENDOR`, `CUSTOMER`, indexed), `is_active` (indexed), `failed_login_attempts`, `locked_until`, `last_login_ip`

### 2.2 `vendors`
- **`VendorApplication`:** `business_name`, `contact_email`, `tax_id` (GST/PAN), `status` (`PENDING`, `APPROVED`, `REJECTED`, `MORE_INFO`), `vendor_id` (unique `VND########`), `reviewed_by` (FK `User`)
- **`VendorProfile`:** `user` (OneToOne `User`), `vendor_id` (unique), `business_name`, `commission_rate` (`Decimal(5,2)`, default `10.00`), `is_active`, `is_verified`
- **`AuditLog`:** `user`, `action` (`VENDOR_APPROVED`, `ORDER_STATUS_CHANGED`, etc.), `target_user`, `target_vendor`, `details` (JSONField), `ip_address`

### 2.3 `catalog`
- **`Category`:** `name` (unique), `slug` (unique), `parent` (self-FK with circular reference protection in `clean()`), `sort_order`, `is_active`
- **`Product`:** `vendor` (FK `VendorProfile`), `category` (FK `Category`), `name`, `slug`, `sku` (unique), `price`, `compare_at_price`, `cost_price`, `status` (`DRAFT`, `ACTIVE`, `INACTIVE`, `OUT_OF_STOCK`), `is_featured`
  - **Indexes:** `(vendor, status)`, `(category, status)`, `(slug)`, `(sku)`
- **`ProductImage`:** `product` (FK `Product`), `image`, `is_primary`, `sort_order`
- **`Inventory`:** `product` (OneToOne `Product`), `quantity`, `reserved_quantity`, `low_stock_threshold` (default `10`), `track_quantity`, `allow_backorder`

### 2.4 `orders`
- **`Cart` / `CartItem`:** `user` (OneToOne `User`), `unique_together = [['cart', 'product']]`
- **`Address`:** `user` (FK), `street_address`, `city`, `state`, `postal_code`, `country` (default `'India'`), `is_default`
- **`Order`:** `order_number` (unique `ORDYYYYMMDDXXXXXX`), `user` (FK), `status` (`PENDING`, `CONFIRMED`, `PROCESSING`, `SHIPPED`, `DELIVERED`, `CANCELLED`, `REFUNDED`), `subtotal`, `shipping_cost`, `tax_amount`, `discount_amount`, `total`
  - **Indexes:** `(user, status)`, `(order_number)`, `(status, created_at)`
- **`OrderItem`:** `order` (FK), `product` (FK), `vendor` (FK), `quantity`, `unit_price`, `total_price`, `status`
- **`Payment`:** `order` (FK), `payment_id` (unique), `method` (`CARD`, `UPI`, `NET_BANKING`, `WALLET`, `COD`), `status`, `amount`, `currency` (default `'INR'`), `gateway_response` (JSONField)

### 2.5 `inventory` (Warehouse, Ledger & Analytics)
- **`Warehouse`:** `code` (unique), `is_default` (unique constraint where `is_default=True`), `status`
- **`WarehouseStock`:** `unique_constraint(warehouse, product)`, check constraints ensuring `quantity >= 0`, `reserved_quantity >= 0`, `damaged_quantity >= 0`
- **`StockMovement` (Append-Only Ledger):** `product`, `warehouse`, `quantity_change`, `movement_type` (`PURCHASE`, `SALE`, `RETURN`, `TRANSFER_IN`, `TRANSFER_OUT`, `ADJUSTMENT`, `CANCELLATION`, `DAMAGE`), `idempotency_key` (unique), `timestamp` (indexed). Enforces immutability by raising `ValidationError` on update or delete.
- **`ForecastModel` / `ForecastPrediction`:** Stores model version, parameters, metrics, and daily predictions (`unique_constraint(forecast_model, product, prediction_date)`).
- **`CustomerSegment` / `CustomerSegmentAssignment`:** RFM segments (`recency_days`, `frequency`, `monetary_value` in INR).
- **`RecommendationCandidate` / `RecommendationEvaluation`:** Precomputed `POPULAR`, `CATEGORY`, `CO_PURCHASE`, `PERSONALIZED` recommendations and `precision_at_k` / `coverage_percentage` logs.
- **`AnalyticalWorkflowRun` & `DataConsistencyLog`:** Execution tracking and automated reconciliation audit logs.
