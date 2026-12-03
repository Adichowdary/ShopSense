"""
Phase 4 UI, Accessibility & Template Rendering Tests.
Verifies customer storefront, vendor portal, admin dashboard, and theme toggle markup.
"""

from decimal import Decimal

import pytest
from django.urls import reverse

from accounts.models import User
from catalog.models import Category, Inventory, Product
from vendors.models import VendorProfile

pytestmark = pytest.mark.django_db


@pytest.fixture
def ui_actors(db):
    admin = User.objects.create_user(
        email="ui_admin@example.com", password="Pass123!", role=User.Role.ADMIN, is_staff=True
    )
    v_user = User.objects.create_user(email="ui_vendor@example.com", password="Pass123!", role=User.Role.VENDOR)
    vendor = VendorProfile.objects.create(
        user=v_user, vendor_id="VNDUI001", business_name="UI Vendor", contact_email=v_user.email, is_active=True
    )
    cust = User.objects.create_user(email="ui_cust@example.com", password="Pass123!", role=User.Role.CUSTOMER)
    cat = Category.objects.create(name="UI Cat", slug="ui-cat")
    prod = Product.objects.create(
        vendor=vendor,
        category=cat,
        name="UI Test Watch",
        slug="ui-test-watch",
        description="Classic timepiece",
        sku="UI-WATCH-1",
        price=Decimal("1999.00"),
        status=Product.Status.ACTIVE,
    )
    Inventory.objects.create(product=prod, quantity=12, low_stock_threshold=3)
    return {"admin": admin, "v_user": v_user, "vendor": vendor, "cust": cust, "prod": prod}


def test_storefront_homepage_theme_toggle_and_snow_scope(client, ui_actors):
    home = client.get(reverse("store:home"))
    assert home.status_code == 200
    html = home.content.decode()
    assert 'id="theme-toggle"' in html
    assert 'id="shopsenseSnowCanvas"' in html
    assert "hero-3d.css" in html
    assert "dark-mode.css" in html

    catalog_page = client.get(reverse("store:product_list"))
    assert catalog_page.status_code == 200
    c_html = catalog_page.content.decode()
    assert 'id="theme-toggle"' in c_html
    assert 'id="shopsenseSnowCanvas"' not in c_html


def test_vendor_portal_uses_vendor_palette_and_renders_cleanly(client, ui_actors):
    client.force_login(ui_actors["v_user"])
    for url_name in ("vendors:dashboard", "vendors:product_list", "vendors:product_create", "vendors:inventory_list", "vendors:analytics", "vendors:reports", "vendors:profile"):
        resp = client.get(reverse(url_name))
        assert resp.status_code == 200
        html = resp.content.decode()
        assert "vendor-portal.css" in html
        assert "vendor-portal-page" in html
        assert 'id="shopsenseSnowCanvas"' not in html


def test_admin_dashboard_renders_kpis_and_theme_support(client, ui_actors):
    client.force_login(ui_actors["admin"])
    resp = client.get(reverse("dashboard:admin_dashboard"))
    assert resp.status_code == 200
    html = resp.content.decode()
    assert "dark-mode.css" in html
    assert 'id="shopsenseSnowCanvas"' not in html


def test_customer_account_greeting_fallbacks_and_no_raw_template_syntax(client, db):
    # 1. Customer with first_name and last_name
    c_full = User.objects.create_user(
        email="adi.jasti@example.com",
        password="Pass123!",
        role=User.Role.CUSTOMER,
        first_name="Adi",
        last_name="Jasti",
    )
    client.force_login(c_full)
    resp = client.get(reverse("accounts:profile"))
    assert resp.status_code == 200
    html = resp.content.decode()
    assert "{{" not in html
    assert "Hello, Adi" in html
    assert "Hello, Adi Jasti" in html

    # 2. Customer with only last_name (missing first_name)
    c_last = User.objects.create_user(
        email="onlylast@example.com",
        password="Pass123!",
        role=User.Role.CUSTOMER,
        first_name="",
        last_name="Jasti",
    )
    client.force_login(c_last)
    resp_last = client.get(reverse("accounts:profile"))
    assert resp_last.status_code == 200
    html_last = resp_last.content.decode()
    assert "{{" not in html_last
    assert "Hello, Jasti" in html_last

    # 3. Customer with only email (missing optional first_name & last_name)
    c_email = User.objects.create_user(
        email="adi.only@example.com",
        password="Pass123!",
        role=User.Role.CUSTOMER,
        first_name="",
        last_name="",
    )
    client.force_login(c_email)
    resp_email = client.get(reverse("accounts:profile"))
    assert resp_email.status_code == 200
    html_email = resp_email.content.decode()
    assert "{{" not in html_email
    assert "Hello, adi.only@example.com" in html_email

    # 4. Unauthenticated visitor
    client.logout()
    anon_home = client.get(reverse("store:home"))
    assert anon_home.status_code == 200
    anon_html = anon_home.content.decode()
    assert "{{" not in anon_html
    assert "Sign In" in anon_html
