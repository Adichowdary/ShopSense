r"""
Isolated Synthetic Large Dataset Generator for ShopSense Milestone 4 Benchmarking.
Generates 100,000+ synthetic transactions in an ISOLATED SQLite database
(data/synthetic_test.sqlite3) - NEVER touches production or active dev databases.

Usage:
    .venv\Scripts\python.exe data\generate_large_dataset.py --orders 100000
"""

import argparse
from datetime import datetime, timedelta
from decimal import Decimal
import json
import os
from pathlib import Path
import random
import sqlite3
import sys
import time

BASE_DIR = Path(__file__).resolve().parent.parent
SYNTHETIC_DB_PATH = BASE_DIR / "data" / "synthetic_test.sqlite3"
SUMMARY_PATH = BASE_DIR / "data" / "dataset_summary.json"

# Ensure project root is on sys.path
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

CATEGORIES = [
    "Electronics",
    "Fashion",
    "Home",
    "Beauty",
    "Sports",
    "Books",
    "Food",
    "Toys",
    "Automotive",
    "Health",
]

PAYMENT_METHODS = ["UPI", "CARD", "NET_BANKING", "COD"]

# 60% delivered, 15% shipped, 10% processing, 10% confirmed, 5% cancelled
STATUS_WEIGHTS = [
    ("DELIVERED", 60),
    ("SHIPPED", 15),
    ("PROCESSING", 10),
    ("CONFIRMED", 10),
    ("CANCELLED", 5),
]
STATUS_POOL = [s for s, w in STATUS_WEIGHTS for _ in range(w)]


def configure_isolated_django():
    """Configure Django ORM to point exclusively to isolated synthetic_test.sqlite3."""
    if SYNTHETIC_DB_PATH.exists():
        SYNTHETIC_DB_PATH.unlink()

    os.environ["DJANGO_SETTINGS_MODULE"] = "config.settings_test"
    import django
    from django.conf import settings

    django.setup()

    # Override default DB to isolated synthetic SQLite file
    settings.DATABASES["default"] = {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": str(SYNTHETIC_DB_PATH),
        "ATOMIC_REQUESTS": False,
        "AUTOCOMMIT": True,
        "CONN_MAX_AGE": 0,
        "OPTIONS": {},
        "TIME_ZONE": None,
    }
    from django.db import connections

    connections.close_all()
    connections["default"].settings_dict["NAME"] = str(SYNTHETIC_DB_PATH)
    connections["default"].settings_dict["ENGINE"] = "django.db.backends.sqlite3"
    connections["default"].close()

    from django.core.management import call_command

    call_command("migrate", "--run-syncdb", verbosity=0)


def generate_dataset(
    num_vendors: int = 50,
    num_products: int = 500,
    num_customers: int = 2000,
    num_orders: int = 100000,
    seed: int = 42,
) -> dict:
    """Generate synthetic marketplace data in isolated SQLite DB and return summary metrics."""
    rng = random.Random(seed)
    t0 = time.perf_counter()

    configure_isolated_django()

    from django.contrib.auth import get_user_model
    from django.contrib.auth.hashers import make_password
    from django.utils import timezone
    from catalog.models import Category, Inventory, Product
    from orders.models import Order, OrderItem, Payment
    from vendors.models import VendorProfile

    User = get_user_model()
    hashed_pw = make_password("SynthPass123!")
    now = timezone.now()

    # 1. Categories
    t_cat = time.perf_counter()
    categories = [
        Category(name=cat, slug=cat.lower().replace(" ", "-"), is_active=True, sort_order=idx)
        for idx, cat in enumerate(CATEGORIES)
    ]
    Category.objects.bulk_create(categories)
    categories = list(Category.objects.all())

    # 2. Vendor Users & VendorProfiles
    vendor_users = [
        User(
            email=f"synth.vendor{i}@example.invalid",
            first_name=f"Vendor{i}",
            last_name="Merchant",
            role=User.Role.VENDOR,
            is_active=True,
            password=hashed_pw,
        )
        for i in range(1, num_vendors + 1)
    ]
    User.objects.bulk_create(vendor_users, batch_size=500)
    vendor_users = list(User.objects.filter(role=User.Role.VENDOR).order_by("id"))

    vendor_profiles = [
        VendorProfile(
            user=u,
            vendor_id=f"VND{10000000 + idx}",
            business_name=f"SynthStore {idx + 1}",
            contact_email=u.email,
            city=rng.choice(["Bengaluru", "Mumbai", "Delhi", "Hyderabad", "Pune", "Chennai"]),
            state="India",
            country="India",
            is_active=True,
            is_verified=True,
        )
        for idx, u in enumerate(vendor_users)
    ]
    VendorProfile.objects.bulk_create(vendor_profiles, batch_size=500)
    vendor_profiles = list(VendorProfile.objects.all())

    # 3. Customer Users
    customer_users = [
        User(
            email=f"synth.customer{i}@example.invalid",
            first_name=f"Customer{i}",
            last_name="Buyer",
            role=User.Role.CUSTOMER,
            is_active=True,
            password=hashed_pw,
            date_joined=now - timedelta(days=rng.randint(1, 365)),
        )
        for i in range(1, num_customers + 1)
    ]
    User.objects.bulk_create(customer_users, batch_size=1000)
    customer_users = list(User.objects.filter(role=User.Role.CUSTOMER).order_by("id"))

    # 4. Products & Inventory
    products = []
    for i in range(1, num_products + 1):
        vendor = rng.choice(vendor_profiles)
        cat = rng.choice(categories)
        price = Decimal(str(rng.randint(500, 50000)))
        products.append(
            Product(
                vendor=vendor,
                category=cat,
                name=f"{cat.name} Product {i}",
                slug=f"synth-prod-{i}",
                description=f"Synthetic benchmark product {i}",
                sku=f"SYNTH-SKU-{i:05d}",
                price=price,
                status=Product.Status.ACTIVE,
            )
        )
    Product.objects.bulk_create(products, batch_size=500)
    products = list(Product.objects.select_related("vendor").all())

    inventories = [
        Inventory(
            product=p,
            quantity=rng.randint(50, 1000),
            reserved_quantity=0,
            low_stock_threshold=15,
        )
        for p in products
    ]
    Inventory.objects.bulk_create(inventories, batch_size=500)

    t_setup = time.perf_counter() - t_cat

    # 5. Bulk Orders, OrderItems, and Payments (100,000+ transactions)
    t_orders_start = time.perf_counter()
    batch_size = 5000
    total_revenue = Decimal("0.00")
    total_order_items = 0
    status_counts = {s: 0 for s, _ in STATUS_WEIGHTS}
    payment_counts = {m: 0 for m in PAYMENT_METHODS}

    # Pre-extract product tuples for fast inner loop
    prod_tuples = [(p.id, p.vendor_id, p.name, p.sku, p.price) for p in products]
    cust_tuples = [(c.id, c.email, c.first_name, c.last_name) for c in customer_users]

    for start_idx in range(0, num_orders, batch_size):
        end_idx = min(start_idx + batch_size, num_orders)
        order_objs = []
        batch_meta = []

        for ord_num in range(start_idx + 1, end_idx + 1):
            cust_id, cust_email, fname, lname = rng.choice(cust_tuples)
            p_id, v_id, p_name, p_sku, p_price = rng.choice(prod_tuples)
            qty = rng.randint(1, 3)
            item_total = p_price * qty
            status = rng.choice(STATUS_POOL)
            method = rng.choice(PAYMENT_METHODS)
            created_at = now - timedelta(
                days=rng.randint(0, 364),
                hours=rng.randint(0, 23),
                minutes=rng.randint(0, 59),
            )

            status_counts[status] += 1
            payment_counts[method] += 1
            if status != "CANCELLED":
                total_revenue += item_total

            order_number = f"SYN{ord_num:010d}"
            order_objs.append(
                Order(
                    order_number=order_number,
                    user_id=cust_id,
                    email=cust_email,
                    status=status,
                    shipping_first_name=fname,
                    shipping_last_name=lname,
                    shipping_address="123 Benchmark Lane",
                    shipping_city="Bengaluru",
                    shipping_state="Karnataka",
                    shipping_postal_code="560001",
                    shipping_country="India",
                    subtotal=item_total,
                    shipping_cost=Decimal("0.00"),
                    tax_amount=Decimal("0.00"),
                    discount_amount=Decimal("0.00"),
                    total=item_total,
                    created_at=created_at,
                )
            )
            batch_meta.append((order_number, p_id, v_id, p_name, p_sku, qty, p_price, item_total, status, method, created_at))

        created_orders = Order.objects.bulk_create(order_objs, batch_size=batch_size)
        order_id_map = {o.order_number: o.id for o in created_orders}

        item_objs = []
        payment_objs = []
        for (
            order_number,
            p_id,
            v_id,
            p_name,
            p_sku,
            qty,
            p_price,
            item_total,
            status,
            method,
            created_at,
        ) in batch_meta:
            oid = order_id_map[order_number]
            item_objs.append(
                OrderItem(
                    order_id=oid,
                    product_id=p_id,
                    vendor_id=v_id,
                    product_name=p_name,
                    product_sku=p_sku,
                    quantity=qty,
                    unit_price=p_price,
                    total_price=item_total,
                    status="CANCELLED" if status == "CANCELLED" else "DELIVERED" if status == "DELIVERED" else "CONFIRMED",
                    created_at=created_at,
                )
            )
            payment_objs.append(
                Payment(
                    order_id=oid,
                    payment_id=f"PAY-{order_number}",
                    method=method,
                    status="REFUNDED" if status == "CANCELLED" else "COMPLETED",
                    amount=item_total,
                    currency="INR",
                    created_at=created_at,
                )
            )

        OrderItem.objects.bulk_create(item_objs, batch_size=batch_size)
        Payment.objects.bulk_create(payment_objs, batch_size=batch_size)
        total_order_items += len(item_objs)

    t_orders = time.perf_counter() - t_orders_start
    total_elapsed = time.perf_counter() - t0

    summary = {
        "database_path": str(SYNTHETIC_DB_PATH),
        "isolated": True,
        "seed": seed,
        "currency": "INR",
        "counts": {
            "categories": len(categories),
            "vendors": len(vendor_profiles),
            "products": len(products),
            "customers": len(customer_users),
            "orders": num_orders,
            "order_items": total_order_items,
            "payments": num_orders,
        },
        "total_non_cancelled_revenue_inr": float(total_revenue),
        "status_distribution": status_counts,
        "payment_method_distribution": payment_counts,
        "benchmarks": {
            "setup_seconds": round(t_setup, 2),
            "orders_generation_seconds": round(t_orders, 2),
            "total_seconds": round(total_elapsed, 2),
            "orders_per_second": round(num_orders / t_orders, 2) if t_orders > 0 else 0.0,
        },
    }

    with open(SUMMARY_PATH, "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2)

    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Generate isolated synthetic dataset for ShopSense benchmarking.")
    parser.add_argument("--orders", type=int, default=100000, help="Number of synthetic orders to generate (default: 100000)")
    parser.add_argument("--seed", type=int, default=42, help="Random seed (default: 42)")
    args = parser.parse_args()

    result = generate_dataset(num_orders=args.orders, seed=args.seed)
    print(json.dumps(result, indent=2))
