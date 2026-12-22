"""
Automated tests for Admin Category Management, Admin Settings, and Customer Account Settings.
"""

from decimal import Decimal
from io import BytesIO

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from PIL import Image

from accounts.models import CustomerAccountSettings, User
from catalog.forms import ProductForm
from catalog.models import Category, Product
from dashboard.models import SiteSettings
from orders.models import Address, Order, Payment
from vendors.models import VendorProfile


def make_test_image(name='cat.png', size=(10, 10), fmt='PNG'):
    buf = BytesIO()
    Image.new('RGB', size, color=(20, 60, 120)).save(buf, format=fmt)
    return SimpleUploadedFile(name, buf.getvalue(), content_type=f'image/{fmt.lower()}')


@pytest.fixture
def admin_user(db):
    return User.objects.create_user(
        email='admin_cat@shopsense.test',
        password='StrongPass!123',
        first_name='Admin',
        last_name='User',
        role=User.Role.ADMIN,
        is_staff=True,
    )


@pytest.fixture
def vendor_user(db):
    user = User.objects.create_user(
        email='vendor_cat@shopsense.test',
        password='StrongPass!123',
        first_name='Vendor',
        last_name='Owner',
        role=User.Role.VENDOR,
    )
    VendorProfile.objects.create(
        user=user,
        vendor_id='VND99887766',
        business_name='Test Vendor Store',
        contact_email='vendor_cat@shopsense.test',
        is_active=True,
        is_verified=True,
    )
    return user


@pytest.fixture
def customer_user(db):
    return User.objects.create_user(
        email='cust_settings@shopsense.test',
        password='StrongPass!123',
        first_name='Customer',
        last_name='One',
        role=User.Role.CUSTOMER,
        phone='9876543210',
    )


@pytest.fixture
def other_customer(db):
    return User.objects.create_user(
        email='other_cust@shopsense.test',
        password='StrongPass!123',
        first_name='Customer',
        last_name='Two',
        role=User.Role.CUSTOMER,
    )


@pytest.mark.django_db
class TestAdminCategoryManagement:
    def test_category_crud_duplicate_toggle_and_delete_protection(self, client, admin_user, vendor_user):
        client.force_login(admin_user)

        # Create category with auto-slug and valid image
        resp = client.post(
            reverse('dashboard:category_create'),
            {
                'name': 'Home Decor',
                'slug': '',
                'description': 'Handcrafted home decor items',
                'image': make_test_image('decor.png'),
                'is_active': 'on',
                'sort_order': '1',
            },
        )
        assert resp.status_code == 302
        category = Category.objects.get(name='Home Decor')
        assert category.slug == 'home-decor'
        assert category.is_active is True

        # Reject duplicate category (case-insensitive)
        dup_resp = client.post(
            reverse('dashboard:category_create'),
            {
                'name': 'home decor',
                'slug': '',
                'description': 'Duplicate',
                'is_active': 'on',
                'sort_order': '2',
            },
        )
        assert dup_resp.status_code == 200
        assert Category.objects.filter(name__iexact='Home Decor').count() == 1

        # Edit category
        edit_resp = client.post(
            reverse('dashboard:category_edit', kwargs={'pk': category.pk}),
            {
                'name': 'Home & Living',
                'slug': 'home-living',
                'description': 'Updated description',
                'is_active': 'on',
                'sort_order': '3',
            },
        )
        assert edit_resp.status_code == 302
        category.refresh_from_db()
        assert category.name == 'Home & Living'
        assert category.slug == 'home-living'

        # Link product and verify deletion is blocked
        vendor = vendor_user.vendor_profile
        product = Product.objects.create(
            vendor=vendor,
            category=category,
            name='Brass Lamp',
            slug='brass-lamp',
            sku='SKU-LAMP-001',
            description='Brass table lamp',
            price=Decimal('1499.00'),
            status=Product.Status.ACTIVE,
        )
        del_resp = client.post(reverse('dashboard:category_delete', kwargs={'pk': category.pk}))
        assert del_resp.status_code == 302
        assert Category.objects.filter(pk=category.pk).exists()

        # Deactivate category instead, and confirm ProductForm keeps it for existing product
        toggle_resp = client.post(reverse('dashboard:category_toggle_status', kwargs={'pk': category.pk}))
        assert toggle_resp.status_code == 302
        category.refresh_from_db()
        assert category.is_active is False

        edit_product_form = ProductForm(instance=product, user=vendor_user)
        assert category in edit_product_form.fields['category'].queryset

        # Unlinked category can be deleted safely
        empty_cat = Category.objects.create(name='Empty Temp', slug='empty-temp')
        del_empty = client.post(reverse('dashboard:category_delete', kwargs={'pk': empty_cat.pk}))
        assert del_empty.status_code == 302
        assert not Category.objects.filter(pk=empty_cat.pk).exists()

    def test_category_admin_only_permissions(self, client, customer_user, vendor_user):
        url = reverse('dashboard:category_list')
        assert client.get(url).status_code == 302

        client.force_login(customer_user)
        assert client.get(url).status_code == 302

        client.force_login(vendor_user)
        assert client.get(url).status_code == 302


@pytest.mark.django_db
class TestAdminSettings:
    def test_admin_settings_persistence_and_permissions(self, client, admin_user, customer_user, vendor_user):
        url = reverse('dashboard:admin_settings')

        # Non-admins blocked
        assert client.get(url).status_code == 302
        client.force_login(customer_user)
        assert client.get(url).status_code == 302
        client.force_login(vendor_user)
        assert client.get(url).status_code == 302

        # Admin can view and persist settings
        client.force_login(admin_user)
        get_resp = client.get(url)
        assert get_resp.status_code == 200
        body = get_resp.content.decode('utf-8')
        assert 'SECRET_KEY' not in body
        assert 'FASTAPI_API_KEY' not in body

        post_resp = client.post(
            url,
            {
                'store_name': 'ShopSense Staging Store',
                'store_description': 'Curated Indian marketplace',
                'contact_email': 'care@shopsense.test',
                'contact_phone': '+91 9876501234',
                'default_currency': 'INR',
                'tax_rate_percent': '12.00',
                'shipping_flat_rate': '49.00',
                'free_shipping_threshold': '1499.00',
                'low_stock_threshold': '15',
                'allow_order_cancellation': 'on',
                'require_delivery_address_checkout': 'on',
                'allow_account_deletion_requests': 'on',
                'enable_email_notifications': 'on',
                'notify_admin_new_order': 'on',
            },
        )
        assert post_resp.status_code == 302
        saved = SiteSettings.get_solo()
        assert saved.store_name == 'ShopSense Staging Store'
        assert saved.tax_rate_percent == Decimal('12.00')
        assert saved.allow_customer_registration is False
        assert saved.updated_by == admin_user

        # Registration toggle blocks new signups when disabled
        client.logout()
        reg_resp = client.get(reverse('accounts:register'))
        assert reg_resp.status_code == 302


@pytest.mark.django_db
class TestCustomerAccountSettings:
    def test_profile_password_addresses_notifications_and_deletion_request(self, client, customer_user):
        client.force_login(customer_user)
        settings_url = reverse('accounts:customer_settings')

        # 1. Profile update
        resp = client.post(
            settings_url,
            {
                'action': 'profile',
                'first_name': 'Updated',
                'last_name': 'Customer',
                'email': 'updated_cust@shopsense.test',
                'phone': '9988776655',
            },
        )
        assert resp.status_code == 302
        customer_user.refresh_from_db()
        assert customer_user.first_name == 'Updated'
        assert customer_user.email == 'updated_cust@shopsense.test'

        # 2. Incorrect current password rejected
        bad_pw = client.post(
            settings_url,
            {
                'action': 'password',
                'old_password': 'WrongPassword!1',
                'new_password1': 'NewStrongPass!456',
                'new_password2': 'NewStrongPass!456',
            },
        )
        assert bad_pw.status_code == 200
        customer_user.refresh_from_db()
        assert customer_user.check_password('StrongPass!123')

        # 3. Valid password change succeeds
        good_pw = client.post(
            settings_url,
            {
                'action': 'password',
                'old_password': 'StrongPass!123',
                'new_password1': 'NewStrongPass!456',
                'new_password2': 'NewStrongPass!456',
            },
        )
        assert good_pw.status_code == 302
        customer_user.refresh_from_db()
        assert customer_user.check_password('NewStrongPass!456')

        # 4. Address create, edit, default, delete
        add_addr = client.post(
            reverse('accounts:address_create'),
            {
                'first_name': 'Updated',
                'last_name': 'Customer',
                'phone': '9988776655',
                'street_address': '42 MG Road, Indiranagar',
                'city': 'Bengaluru',
                'state': 'Karnataka',
                'postal_code': '560038',
                'country': 'India',
                'is_default': 'on',
            },
        )
        assert add_addr.status_code == 302
        addr = Address.objects.get(user=customer_user)
        assert addr.is_default is True

        edit_addr = client.post(
            reverse('accounts:address_edit', kwargs={'pk': addr.pk}),
            {
                'first_name': 'Updated',
                'last_name': 'Customer',
                'phone': '9988776655',
                'street_address': '99 Church Street',
                'city': 'Bengaluru',
                'state': 'Karnataka',
                'postal_code': '560001',
                'country': 'India',
                'is_default': 'on',
            },
        )
        assert edit_addr.status_code == 302
        addr.refresh_from_db()
        assert addr.city == 'Bengaluru'
        assert addr.postal_code == '560001'

        # 5. Notification & privacy preferences
        notif_resp = client.post(
            settings_url,
            {
                'action': 'notifications',
                'notify_order_updates': 'on',
                'notify_promotions': 'on',
                'notify_security_alerts': 'on',
            },
        )
        assert notif_resp.status_code == 302
        acct_settings = CustomerAccountSettings.get_for_user(customer_user)
        assert acct_settings.notify_promotions is True

        # 6. Account deletion request preserves order & payment history
        order = Order.objects.create(
            user=customer_user,
            order_number='ORD202612080001',
            shipping_first_name='Updated',
            shipping_last_name='Customer',
            shipping_address='99 Church Street',
            shipping_city='Bengaluru',
            shipping_state='Karnataka',
            shipping_postal_code='560001',
            shipping_country='India',
            subtotal=Decimal('500.00'),
            total=Decimal('500.00'),
        )
        Payment.objects.create(
            order=order,
            payment_id='PAY-DEL-001',
            method=Payment.Method.UPI,
            status=Payment.Status.COMPLETED,
            amount=Decimal('500.00'),
        )

        del_req = client.post(
            settings_url,
            {
                'action': 'deletion_request',
                'current_password': 'NewStrongPass!456',
                'deletion_reason': 'Testing deletion workflow',
                'confirm_deletion': 'on',
            },
        )
        assert del_req.status_code == 302
        acct_settings.refresh_from_db()
        assert acct_settings.deletion_requested is True
        assert Order.objects.filter(pk=order.pk).exists()
        assert Payment.objects.filter(order=order).exists()

    def test_customer_isolation_and_auth_guards(self, client, customer_user, other_customer):
        # Anonymous rejected
        assert client.get(reverse('accounts:customer_settings')).status_code == 302
        login_html = client.get(reverse('accounts:login')).content.decode('utf-8')
        assert 'Account Settings' not in login_html

        # IDOR protection on another customer's address
        other_addr = Address.objects.create(
            user=other_customer,
            first_name='Other',
            last_name='User',
            phone='9123456789',
            street_address='10 Park Street',
            city='Kolkata',
            state='West Bengal',
            postal_code='700016',
            country='India',
        )
        client.force_login(customer_user)
        assert client.get(reverse('accounts:address_edit', kwargs={'pk': other_addr.pk})).status_code == 404
        assert client.post(reverse('accounts:address_delete', kwargs={'pk': other_addr.pk})).status_code == 404
        assert Address.objects.filter(pk=other_addr.pk).exists()
