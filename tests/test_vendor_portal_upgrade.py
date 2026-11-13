"""
End-to-End Test Suite for ShopSense Vendor Portal and Dashboard Upgrade.
Tests vendor login redirection, role-based access control, real database dashboard metrics,
multi-product creation, live pricing & discount calculations, inventory management,
cross-vendor isolation, and order fulfillment.
"""

from decimal import Decimal
import io
import pytest
from PIL import Image

from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse

from accounts.models import User
from catalog.models import Category, Inventory, Product, ProductImage
from orders.models import Order, OrderItem
from vendors.models import VendorProfile


def create_dummy_image(name='test_product.jpg', size=(400, 400), color=(37, 99, 235)):
    """Create a temporary in-memory JPEG image file for upload testing."""
    file_obj = io.BytesIO()
    image = Image.new('RGB', size, color=color)
    image.save(file_obj, format='JPEG')
    file_obj.seek(0)
    return SimpleUploadedFile(name, file_obj.read(), content_type='image/jpeg')


@pytest.fixture
def vendor_user(db):
    """Create an active vendor user with associated VendorProfile."""
    user = User.objects.create_user(
        email='vendor1@shopsense.com',
        password='VendorPassword123!',
        first_name='Alpha',
        last_name='Merchant',
        role=User.Role.VENDOR,
        is_active=True,
    )
    profile = VendorProfile.objects.create(
        user=user,
        vendor_id='VND10000001',
        business_name='Alpha Electronics Store',
        business_description='Top tier consumer electronics and audio gear',
        contact_email='alpha@store.com',
        contact_phone='+91 98765 00001',
        business_address='101 Market Lane',
        city='Bengaluru',
        state='Karnataka',
        postal_code='560001',
        country='India',
        tax_id='GSTINALPHA123',
        commission_rate=Decimal('10.00'),
        is_active=True,
        is_verified=True,
    )
    return user


@pytest.fixture
def other_vendor_user(db):
    """Create a second distinct vendor for cross-vendor isolation tests."""
    user = User.objects.create_user(
        email='vendor2@shopsense.com',
        password='VendorPassword123!',
        first_name='Beta',
        last_name='Retailer',
        role=User.Role.VENDOR,
        is_active=True,
    )
    profile = VendorProfile.objects.create(
        user=user,
        vendor_id='VND20000002',
        business_name='Beta Apparel House',
        contact_email='beta@apparel.com',
        is_active=True,
        is_verified=True,
    )
    return user


@pytest.fixture
def customer_user(db):
    """Create a standard customer user."""
    return User.objects.create_user(
        email='customer@example.com',
        password='CustomerPass123!',
        first_name='Jane',
        last_name='Customer',
        role=User.Role.CUSTOMER,
        is_active=True,
    )


@pytest.fixture
def sample_category(db):
    """Create an active catalog category."""
    return Category.objects.create(
        name='Audio & Headphones',
        slug='audio-headphones',
        description='Premium headphones, earphones and speakers',
        is_active=True,
    )


@pytest.mark.django_db
class TestVendorAuthenticationAndRedirection:
    """Verify vendor login flow and direct post-login redirection."""

    def test_vendor_login_redirects_to_vendor_dashboard(self, client, vendor_user):
        """Vendor logging in without next parameter must redirect to vendors:dashboard."""
        login_url = reverse('accounts:login')
        response = client.post(login_url, {
            'username': vendor_user.email,
            'password': 'VendorPassword123!',
        })
        assert response.status_code == 302
        assert response.url == reverse('vendors:dashboard')

    def test_unauthenticated_user_redirected_from_vendor_dashboard(self, client):
        """Unauthenticated access to vendor dashboard redirects to login."""
        url = reverse('vendors:dashboard')
        response = client.get(url)
        assert response.status_code == 302
        assert reverse('accounts:login') in response.url

    def test_customer_user_forbidden_from_vendor_dashboard(self, client, customer_user):
        """Customer role cannot access vendor dashboard."""
        client.force_login(customer_user)
        url = reverse('vendors:dashboard')
        response = client.get(url)
        assert response.status_code == 302
        assert reverse('accounts:login') in response.url


@pytest.mark.django_db
class TestVendorDashboardMetrics:
    """Test real database metrics calculation on the Vendor Dashboard."""

    def test_dashboard_real_metrics_display(self, client, vendor_user, sample_category):
        """Vendor dashboard must aggregate real database counts accurately."""
        client.force_login(vendor_user)
        vendor = vendor_user.vendor_profile

        # Create active and draft products
        p1 = Product.objects.create(
            vendor=vendor,
            category=sample_category,
            name='Noise Cancelling Over-Ear',
            slug='noise-cancelling-over-ear',
            sku='ALPHA-NC-001',
            price=Decimal('199.99'),
            compare_at_price=Decimal('249.99'),
            status=Product.Status.ACTIVE,
        )
        Inventory.objects.create(product=p1, quantity=15, low_stock_threshold=5)

        p2 = Product.objects.create(
            vendor=vendor,
            category=sample_category,
            name='Wireless Earbuds Pro',
            slug='wireless-earbuds-pro',
            sku='ALPHA-EP-002',
            price=Decimal('79.99'),
            status=Product.Status.ACTIVE,
        )
        Inventory.objects.create(product=p2, quantity=3, low_stock_threshold=5)  # low stock!

        p3 = Product.objects.create(
            vendor=vendor,
            category=sample_category,
            name='Draft Gaming Headset',
            slug='draft-gaming-headset',
            sku='ALPHA-GH-003',
            price=Decimal('49.99'),
            status=Product.Status.DRAFT,
        )
        Inventory.objects.create(product=p3, quantity=0, low_stock_threshold=5)  # out of stock!

        # Create an order with items from this vendor
        order = Order.objects.create(
            order_number='ORD-VENDOR-001',
            user=vendor_user,
            shipping_first_name='Buyer',
            shipping_last_name='One',
            shipping_address='200 Tech Ave',
            shipping_city='Bengaluru',
            shipping_state='Karnataka',
            shipping_postal_code='560001',
            shipping_country='India',
            phone='+919876543210',
            subtotal=Decimal('279.98'),
            total=Decimal('279.98'),
            status=Order.Status.PROCESSING,
        )
        OrderItem.objects.create(
            order=order,
            vendor=vendor,
            product=p1,
            product_name=p1.name,
            product_sku=p1.sku,
            unit_price=p1.price,
            quantity=1,
            total_price=p1.price,
            status=OrderItem.Status.CONFIRMED,
        )
        OrderItem.objects.create(
            order=order,
            vendor=vendor,
            product=p2,
            product_name=p2.name,
            product_sku=p2.sku,
            unit_price=p2.price,
            quantity=1,
            total_price=p2.price,
            status=OrderItem.Status.PROCESSING,
        )

        response = client.get(reverse('vendors:dashboard'))
        assert response.status_code == 200
        stats = response.context['stats']

        assert stats['total_products'] == 3
        assert stats['active_products'] == 2
        assert stats['low_stock_products'] == 1
        assert stats['out_of_stock_products'] == 1
        assert stats['total_orders'] == 1
        assert stats['total_sales'] == 2
        assert stats['total_revenue'] == Decimal('279.98')
        assert len(response.context['recent_orders']) == 1
        assert len(response.context['bestsellers']) == 2


@pytest.mark.django_db
class TestVendorProductCreationAndPricing:
    """Test product creation, live price calculation, auto-SKU, and image uploads."""

    def test_product_create_with_discount_calculation(self, client, vendor_user, sample_category):
        """Creating product with regular price $100 and 20% discount computes $80 selling price."""
        client.force_login(vendor_user)
        vendor = vendor_user.vendor_profile

        dummy_img = create_dummy_image('headphone.jpg')

        data = {
            'name': 'Studio Reference Headphones',
            'category': sample_category.pk,
            'sku': '',  # test auto-sku generation
            'compare_at_price': '100.00',
            'discount_percentage': '20.00',
            'price': '80.00',
            'quantity': '25',
            'low_stock_threshold': '5',
            'description': 'Studio quality audio monitors with balanced response.',
            'short_description': 'Professional headphones',
            'status': Product.Status.ACTIVE,
            'images': dummy_img,
            'primary_image_index': '0',
        }

        response = client.post(reverse('vendors:product_create'), data)
        assert response.status_code == 302
        assert response.url == reverse('vendors:product_list')

        product = Product.objects.get(name='Studio Reference Headphones')
        assert product.vendor == vendor
        assert product.sku != ''
        assert product.sku.startswith(vendor.vendor_id[:4].upper())
        assert product.price == Decimal('80.00')
        assert product.compare_at_price == Decimal('100.00')
        assert product.status == Product.Status.ACTIVE
        assert product.published_at is not None

        # Verify inventory was created
        assert hasattr(product, 'inventory')
        assert product.inventory.quantity == 25
        assert product.inventory.low_stock_threshold == 5

        # Verify image was saved and marked primary
        assert product.images.count() == 1
        assert product.images.first().is_primary is True

    def test_product_create_save_and_add_another(self, client, vendor_user, sample_category):
        """Submitting with save_and_add_another redirects back to creation page."""
        client.force_login(vendor_user)

        data = {
            'name': 'Portable Bluetooth Speaker',
            'category': sample_category.pk,
            'sku': 'SPK-BT-001',
            'compare_at_price': '59.99',
            'price': '49.99',
            'quantity': '10',
            'low_stock_threshold': '3',
            'description': 'Water resistant speaker with 12 hour battery life.',
            'status': Product.Status.ACTIVE,
            'save_and_add_another': '1',
        }

        response = client.post(reverse('vendors:product_create'), data)
        assert response.status_code == 302
        assert response.url == reverse('vendors:product_create')

        assert Product.objects.filter(sku='SPK-BT-001').exists()


@pytest.mark.django_db
class TestVendorProductManagementAndIsolation:
    """Test product editing, deletion, toggling status, and cross-vendor security."""

    def test_vendor_can_update_own_product(self, client, vendor_user, sample_category):
        """Vendor can successfully edit their product and inventory quantity."""
        client.force_login(vendor_user)
        vendor = vendor_user.vendor_profile

        product = Product.objects.create(
            vendor=vendor,
            category=sample_category,
            name='Original Speaker',
            slug='original-speaker',
            sku='ORIG-SPK-01',
            price=Decimal('50.00'),
            compare_at_price=Decimal('60.00'),
            status=Product.Status.DRAFT,
        )
        Inventory.objects.create(product=product, quantity=5, low_stock_threshold=2)

        edit_url = reverse('vendors:product_edit', kwargs={'pk': product.pk})
        response = client.post(edit_url, {
            'name': 'Updated Premium Speaker',
            'category': sample_category.pk,
            'sku': 'ORIG-SPK-01',
            'compare_at_price': '70.00',
            'price': '56.00',
            'quantity': '40',
            'low_stock_threshold': '10',
            'description': 'Updated specifications and materials.',
            'status': Product.Status.ACTIVE,
        })
        assert response.status_code == 302
        assert response.url == reverse('vendors:product_list')

        product.refresh_from_db()
        assert product.name == 'Updated Premium Speaker'
        assert product.price == Decimal('56.00')
        assert product.compare_at_price == Decimal('70.00')
        assert product.status == Product.Status.ACTIVE
        assert product.inventory.quantity == 40
        assert product.inventory.low_stock_threshold == 10

    def test_cross_vendor_isolation_edit_forbidden(self, client, vendor_user, other_vendor_user, sample_category):
        """Vendor A cannot edit Vendor B's product (must return 404)."""
        # Create product belonging to other vendor
        other_product = Product.objects.create(
            vendor=other_vendor_user.vendor_profile,
            category=sample_category,
            name='Competitor Product',
            slug='competitor-product',
            sku='COMP-001',
            price=Decimal('120.00'),
        )

        client.force_login(vendor_user)
        edit_url = reverse('vendors:product_edit', kwargs={'pk': other_product.pk})
        response = client.get(edit_url)
        assert response.status_code == 404

    def test_cross_vendor_isolation_delete_forbidden(self, client, vendor_user, other_vendor_user, sample_category):
        """Vendor A cannot delete Vendor B's product."""
        other_product = Product.objects.create(
            vendor=other_vendor_user.vendor_profile,
            category=sample_category,
            name='Competitor Secure Product',
            slug='competitor-secure-product',
            sku='COMP-SEC-002',
            price=Decimal('99.00'),
        )

        client.force_login(vendor_user)
        delete_url = reverse('vendors:product_delete', kwargs={'pk': other_product.pk})
        response = client.post(delete_url)
        assert response.status_code == 404
        assert Product.objects.filter(pk=other_product.pk).exists()

    def test_vendor_toggle_product_status(self, client, vendor_user, sample_category):
        """Vendor can toggle product status between ACTIVE and INACTIVE."""
        client.force_login(vendor_user)
        product = Product.objects.create(
            vendor=vendor_user.vendor_profile,
            category=sample_category,
            name='Toggle Device',
            slug='toggle-device',
            sku='TOG-001',
            price=Decimal('29.99'),
            status=Product.Status.ACTIVE,
        )

        url = reverse('vendors:product_toggle_status', kwargs={'pk': product.pk})
        response = client.post(url, HTTP_X_REQUESTED_WITH='XMLHttpRequest')
        assert response.status_code == 200
        data = response.json()
        assert data['status'] == Product.Status.INACTIVE
        assert data['is_active'] is False

        # Toggle back
        response = client.post(url, HTTP_X_REQUESTED_WITH='XMLHttpRequest')
        assert response.status_code == 200
        data = response.json()
        assert data['status'] == Product.Status.ACTIVE
        assert data['is_active'] is True


@pytest.mark.django_db
class TestVendorInventoryManagement:
    """Test inventory listing, atomic stock updates, and status transitions."""

    def test_inventory_list_view(self, client, vendor_user, sample_category):
        """Vendor can view inventory list filtered by low stock."""
        client.force_login(vendor_user)
        vendor = vendor_user.vendor_profile

        p1 = Product.objects.create(
            vendor=vendor,
            category=sample_category,
            name='High Stock Product',
            slug='high-stock',
            sku='HS-001',
            price=Decimal('10.00'),
        )
        Inventory.objects.create(product=p1, quantity=100, low_stock_threshold=10)

        p2 = Product.objects.create(
            vendor=vendor,
            category=sample_category,
            name='Low Stock Product',
            slug='low-stock',
            sku='LS-002',
            price=Decimal('15.00'),
        )
        Inventory.objects.create(product=p2, quantity=4, low_stock_threshold=10)

        url = reverse('vendors:inventory_list') + '?filter=low_stock'
        response = client.get(url)
        assert response.status_code == 200
        inventories = list(response.context['inventories'])
        assert len(inventories) == 1
        assert inventories[0].product.sku == 'LS-002'

    def test_atomic_inventory_update_and_out_of_stock_transition(self, client, vendor_user, sample_category):
        """Updating inventory to 0 changes product status to OUT_OF_STOCK."""
        client.force_login(vendor_user)
        vendor = vendor_user.vendor_profile

        product = Product.objects.create(
            vendor=vendor,
            category=sample_category,
            name='Transition Item',
            slug='transition-item',
            sku='TRANS-001',
            price=Decimal('20.00'),
            status=Product.Status.ACTIVE,
        )
        inventory = Inventory.objects.create(product=product, quantity=5, low_stock_threshold=2)

        url = reverse('vendors:inventory_update', kwargs={'pk': inventory.pk})
        # Set quantity to 0
        response = client.post(url, {'quantity': '0', 'low_stock_threshold': '2'})
        assert response.status_code == 302

        inventory.refresh_from_db()
        product.refresh_from_db()
        assert inventory.quantity == 0
        assert product.status == Product.Status.OUT_OF_STOCK

        # Restock: set quantity back to 20
        response = client.post(url, {'quantity': '20', 'low_stock_threshold': '2'})
        assert response.status_code == 302

        inventory.refresh_from_db()
        product.refresh_from_db()
        assert inventory.quantity == 20
        assert product.status == Product.Status.ACTIVE
