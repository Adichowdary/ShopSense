"""
Views for ShopSense Vendors app.
"""

from decimal import Decimal
import logging
import uuid

from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin, UserPassesTestMixin
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Count, F, Q, Sum
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse, reverse_lazy
from django.utils import timezone
from django.utils.text import slugify
from django.utils.translation import gettext_lazy as _
from django.views.generic import (
    CreateView,
    DetailView,
    ListView,
    TemplateView,
    UpdateView,
    View,
)

from catalog.models import Category, Inventory, Product, ProductImage
from orders.models import Order, OrderItem
from orders.permissions import VendorRequiredMixin
from .forms import (
    AdminVendorActionForm,
    VendorApplicationForm,
    VendorInventoryUpdateForm,
    VendorProductForm,
    VendorProfileForm,
)
from .models import AuditLog, VendorApplication, VendorProfile

logger = logging.getLogger(__name__)


class VendorOnboardingView(CreateView):
    """Public vendor onboarding/application view."""

    model = VendorApplication
    form_class = VendorApplicationForm
    template_name = 'vendors/onboarding.html'
    success_url = reverse_lazy('vendors:application_submitted')

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['page_title'] = _('Become a Vendor')
        context['steps'] = [
            {'number': 1, 'title': _('Business Info'), 'active': True},
            {'number': 2, 'title': _('Contact Details'), 'active': False},
            {'number': 3, 'title': _('Review & Submit'), 'active': False},
        ]
        return context

    def form_valid(self, form):
        response = super().form_valid(form)
        logger.info(f'New vendor application submitted: {self.object.business_name} ({self.object.vendor_id})')
        messages.success(
            self.request,
            _('Your application has been submitted successfully! '
              'Your vendor ID is %(vendor_id)s. We will review your application and contact you at %(email)s.') %
            {'vendor_id': self.object.vendor_id, 'email': self.object.contact_email}
        )
        # Store application ID in session for success page
        self.request.session['vendor_application_id'] = self.object.pk
        return response


class ApplicationSubmittedView(TemplateView):
    """View shown after successful vendor application submission."""

    template_name = 'vendors/application_submitted.html'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['page_title'] = _('Application Submitted')

        # Get the latest application for this session/user
        application_id = self.request.session.get('vendor_application_id')
        if application_id:
            try:
                from .models import VendorApplication
                application = VendorApplication.objects.get(pk=application_id)
                context.update({
                    'vendor_id': application.vendor_id,
                    'business_name': application.business_name,
                    'contact_email': application.contact_email,
                    'submitted_at': application.submitted_at,
                })
            except VendorApplication.DoesNotExist:
                pass

        return context


class AdminRequiredMixin(UserPassesTestMixin):
    """Mixin enforcing administrator access."""

    def test_func(self):
        return bool(
            self.request.user.is_authenticated
            and hasattr(self.request.user, 'can_access_admin_dashboard')
            and self.request.user.can_access_admin_dashboard()
        )

    def handle_no_permission(self):
        messages.error(self.request, _('You do not have permission to access the admin dashboard.'))
        return redirect('accounts:login')


class VendorApplicationListView(LoginRequiredMixin, AdminRequiredMixin, ListView):
    """Admin view for listing vendor applications."""

    model = VendorApplication
    template_name = 'dashboard/vendors/applications.html'
    context_object_name = 'applications'
    paginate_by = 20

    def test_func(self):
        return self.request.user.can_access_admin_dashboard()

    def get_queryset(self):
        queryset = super().get_queryset().select_related('reviewed_by')
        status = self.request.GET.get('status')
        if status:
            queryset = queryset.filter(status=status)
        search = self.request.GET.get('search')
        if search:
            queryset = queryset.filter(
                Q(business_name__icontains=search) |
                Q(contact_email__icontains=search) |
                Q(vendor_id__icontains=search)
            )
        return queryset

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['page_title'] = _('Vendor Applications')
        context['status_choices'] = VendorApplication.Status.choices
        context['current_status'] = self.request.GET.get('status', '')
        context['search_query'] = self.request.GET.get('search', '')
        # Statistics
        context['stats'] = {
            'total': VendorApplication.objects.count(),
            'pending': VendorApplication.objects.filter(status=VendorApplication.Status.PENDING).count(),
            'approved': VendorApplication.objects.filter(status=VendorApplication.Status.APPROVED).count(),
            'rejected': VendorApplication.objects.filter(status=VendorApplication.Status.REJECTED).count(),
            'more_info': VendorApplication.objects.filter(status=VendorApplication.Status.MORE_INFO).count(),
        }
        return context


class VendorApplicationDetailView(LoginRequiredMixin, AdminRequiredMixin, DetailView):
    """Admin view for vendor application details."""

    model = VendorApplication
    template_name = 'dashboard/vendors/application_detail.html'
    context_object_name = 'application'
    pk_url_kwarg = 'pk'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['page_title'] = _('Application Details')
        context['action_form'] = AdminVendorActionForm()
        return context


class VendorApplicationActionView(LoginRequiredMixin, AdminRequiredMixin, TemplateView):
    """Handle admin actions on vendor applications."""

    def post(self, request, pk):
        application = get_object_or_404(VendorApplication, pk=pk)
        form = AdminVendorActionForm(request.POST)

        if form.is_valid():
            action = form.cleaned_data['action']
            notes = form.cleaned_data['notes']

            if action == 'approve':
                application.approve(request.user, notes)
                # Get the created vendor profile for audit log
                vendor_profile = VendorProfile.objects.get(vendor_id=application.vendor_id)
                AuditLog.objects.create(
                    user=request.user,
                    action=AuditLog.ActionType.VENDOR_APPROVED,
                    target_user=application.applicant_user,
                    target_vendor=vendor_profile,
                    details={'vendor_id': application.vendor_id, 'business_name': application.business_name},
                    ip_address=self.get_client_ip(request),
                    user_agent=request.META.get('HTTP_USER_AGENT', ''),
                )
                messages.success(request, _('Vendor application approved successfully.'))

            elif action == 'reject':
                application.reject(request.user, notes)
                AuditLog.objects.create(
                    user=request.user,
                    action=AuditLog.ActionType.VENDOR_REJECTED,
                    target_user=application.applicant_user,
                    details={'vendor_id': application.vendor_id, 'business_name': application.business_name, 'reason': notes},
                    ip_address=self.get_client_ip(request),
                    user_agent=request.META.get('HTTP_USER_AGENT', ''),
                )
                messages.success(request, _('Vendor application rejected.'))

            elif action == 'more_info':
                application.request_more_info(request.user, notes)
                messages.success(request, _('More information requested from vendor.'))

            logger.info(f'Admin {request.user.email} {action}d vendor application {application.vendor_id}')

        return redirect('dashboard:vendor_application_detail', pk=pk)

    def get_client_ip(self, request):
        x_forwarded_for = request.META.get('HTTP_X_FORWARDED_FOR')
        if x_forwarded_for:
            return x_forwarded_for.split(',')[0].strip()
        return request.META.get('REMOTE_ADDR', '')


class VendorListView(LoginRequiredMixin, AdminRequiredMixin, ListView):
    """Admin view for listing approved vendors."""

    model = VendorProfile
    template_name = 'dashboard/vendors/list.html'
    context_object_name = 'vendors'
    paginate_by = 20

    def get_queryset(self):
        queryset = super().get_queryset().select_related('user')
        search = self.request.GET.get('search')
        if search:
            queryset = queryset.filter(
                Q(business_name__icontains=search) |
                Q(contact_email__icontains=search) |
                Q(vendor_id__icontains=search)
            )
        status = self.request.GET.get('status')
        if status == 'active':
            queryset = queryset.filter(is_active=True)
        elif status == 'inactive':
            queryset = queryset.filter(is_active=False)
        return queryset

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['page_title'] = _('Vendors')
        context['search_query'] = self.request.GET.get('search', '')
        context['current_status'] = self.request.GET.get('status', '')
        return context


class VendorDetailView(LoginRequiredMixin, AdminRequiredMixin, DetailView):
    """Admin view for vendor details."""

    model = VendorProfile
    template_name = 'dashboard/vendors/detail.html'
    context_object_name = 'vendor'
    pk_url_kwarg = 'pk'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['page_title'] = _('Vendor Details')
        # Get audit logs for this vendor
        context['audit_logs'] = AuditLog.objects.filter(
            target_vendor=self.object
        ).select_related('user')[:20]
        return context


# ==============================================================================
# Vendor Self-Service Portal & Management Views
# ==============================================================================


class VendorDashboardView(VendorRequiredMixin, TemplateView):
    """
    Main Vendor Dashboard displaying real database metrics, recent orders,
    bestselling products, stock alerts, and quick actions.
    """

    template_name = 'vendors/dashboard.html'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        vendor = self.request.user.vendor_profile

        # Product metrics
        products = Product.objects.filter(vendor=vendor)
        total_products = products.count()
        active_products = products.filter(status=Product.Status.ACTIVE).count()
        out_of_stock_products = products.filter(
            Q(status=Product.Status.OUT_OF_STOCK) | Q(inventory__quantity=0)
        ).count()
        low_stock_products = products.filter(
            inventory__quantity__gt=0,
            inventory__quantity__lte=F('inventory__low_stock_threshold'),
        ).count()

        # Order & revenue metrics
        vendor_items = OrderItem.objects.filter(vendor=vendor)
        vendor_orders = (
            Order.objects.filter(items__vendor=vendor)
            .distinct()
            .select_related('user')
            .prefetch_related('items__product')
            .order_by('-created_at')
        )
        total_orders = vendor_orders.count()
        pending_orders = Order.objects.filter(
            items__vendor=vendor,
            items__status__in=[OrderItem.Status.PENDING, OrderItem.Status.CONFIRMED, OrderItem.Status.PROCESSING],
        ).distinct().count()
        completed_orders = Order.objects.filter(
            items__vendor=vendor, items__status=OrderItem.Status.DELIVERED
        ).distinct().count()

        sales_agg = vendor_items.filter(~Q(status=OrderItem.Status.CANCELLED)).aggregate(
            total_sales=Sum('quantity'),
            total_revenue=Sum('total_price'),
        )
        total_sales = sales_agg['total_sales'] or 0
        total_revenue = sales_agg['total_revenue'] or Decimal('0.00')

        # Recent 5 orders for this vendor
        recent_orders = list(vendor_orders[:5])
        for o in recent_orders:
            o.vendor_items_list = [i for i in o.items.all() if i.vendor_id == vendor.pk]
            o.vendor_subtotal = sum(i.total_price for i in o.vendor_items_list)
            o.vendor_items_count = sum(i.quantity for i in o.vendor_items_list)
            if o.vendor_items_list:
                o.vendor_item_status = o.vendor_items_list[0].status
                o.vendor_item_status_display = o.vendor_items_list[0].get_status_display()
            else:
                o.vendor_item_status = o.status
                o.vendor_item_status_display = o.get_status_display()

        # Best-selling products (top 5)
        bestsellers = list(
            vendor_items.filter(~Q(status=OrderItem.Status.CANCELLED))
            .values('product__id', 'product__name', 'product__sku', 'product__price')
            .annotate(units_sold=Sum('quantity'), revenue=Sum('total_price'))
            .order_by('-units_sold')[:5]
        )
        for b in bestsellers:
            img = ProductImage.objects.filter(product_id=b['product__id'], is_primary=True).first()
            if not img:
                img = ProductImage.objects.filter(product_id=b['product__id']).first()
            b['image_url'] = img.image.url if (img and img.image) else None

        # 7-day daily sales overview for charts
        today = timezone.now().date()
        daily_sales = []
        for i in range(6, -1, -1):
            day = today - timezone.timedelta(days=i)
            day_items = vendor_items.filter(
                ~Q(status=OrderItem.Status.CANCELLED),
                created_at__date=day,
            )
            day_rev = day_items.aggregate(t=Sum('total_price'))['t'] or Decimal('0.00')
            day_units = day_items.aggregate(t=Sum('quantity'))['t'] or 0
            daily_sales.append({
                'date': day.strftime('%b %d'),
                'day_name': day.strftime('%a'),
                'revenue': float(day_rev),
                'units': day_units,
            })

        context.update({
            'page_title': _('Vendor Dashboard'),
            'vendor': vendor,
            'stats': {
                'total_products': total_products,
                'active_products': active_products,
                'out_of_stock_products': out_of_stock_products,
                'low_stock_products': low_stock_products,
                'total_orders': total_orders,
                'pending_orders': pending_orders,
                'completed_orders': completed_orders,
                'total_sales': total_sales,
                'total_revenue': total_revenue,
            },
            'recent_orders': recent_orders,
            'bestsellers': bestsellers,
            'daily_sales': daily_sales,
        })
        return context


class VendorProductListView(VendorRequiredMixin, ListView):
    """
    Vendor products catalog view with search, multi-faceted filtering,
    sorting, stock indicators, and quick management actions.
    """

    model = Product
    template_name = 'vendors/products/product_list.html'
    context_object_name = 'products'
    paginate_by = 12

    def get_queryset(self):
        vendor = self.request.user.vendor_profile
        queryset = (
            Product.objects.filter(vendor=vendor)
            .select_related('category', 'inventory')
            .prefetch_related('images')
        )

        # Search query
        search = self.request.GET.get('search', '').strip()
        if search:
            queryset = queryset.filter(
                Q(name__icontains=search) | Q(sku__icontains=search) | Q(description__icontains=search)
            )

        # Category filter
        category_id = self.request.GET.get('category', '').strip()
        if category_id:
            queryset = queryset.filter(category_id=category_id)

        # Status filter
        status = self.request.GET.get('status', '').strip()
        if status:
            queryset = queryset.filter(status=status)

        # Stock status filter
        stock_status = self.request.GET.get('stock_status', '').strip()
        if stock_status == 'out_of_stock':
            queryset = queryset.filter(Q(inventory__quantity=0) | Q(status=Product.Status.OUT_OF_STOCK))
        elif stock_status == 'low_stock':
            queryset = queryset.filter(
                inventory__quantity__gt=0,
                inventory__quantity__lte=F('inventory__low_stock_threshold'),
            )
        elif stock_status == 'in_stock':
            queryset = queryset.filter(
                inventory__quantity__gt=F('inventory__low_stock_threshold')
            ).exclude(status=Product.Status.OUT_OF_STOCK)

        # Price range filter
        min_price = self.request.GET.get('min_price', '').strip()
        if min_price:
            try:
                queryset = queryset.filter(price__gte=Decimal(min_price))
            except Exception:
                pass

        max_price = self.request.GET.get('max_price', '').strip()
        if max_price:
            try:
                queryset = queryset.filter(price__lte=Decimal(max_price))
            except Exception:
                pass

        # Sorting
        sort = self.request.GET.get('sort', '-created_at').strip()
        sort_map = {
            '-created_at': '-created_at',
            'created_at': 'created_at',
            'price_asc': 'price',
            'price_desc': '-price',
            'name_asc': 'name',
            'name_desc': '-name',
            'stock_asc': 'inventory__quantity',
            'stock_desc': '-inventory__quantity',
        }
        order_field = sort_map.get(sort, '-created_at')
        return queryset.order_by(order_field)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        vendor = self.request.user.vendor_profile

        # Aggregate counts for quick filter tabs
        all_products = Product.objects.filter(vendor=vendor)
        context.update({
            'page_title': _('Product Catalog | Vendor Portal'),
            'categories': Category.objects.filter(is_active=True).order_by('name'),
            'status_choices': Product.Status.choices,
            'current_search': self.request.GET.get('search', '').strip(),
            'current_category': self.request.GET.get('category', '').strip(),
            'current_status': self.request.GET.get('status', '').strip(),
            'current_stock_status': self.request.GET.get('stock_status', '').strip(),
            'current_sort': self.request.GET.get('sort', '-created_at').strip(),
            'current_min_price': self.request.GET.get('min_price', '').strip(),
            'current_max_price': self.request.GET.get('max_price', '').strip(),
            'counts': {
                'total': all_products.count(),
                'active': all_products.filter(status=Product.Status.ACTIVE).count(),
                'draft': all_products.filter(status=Product.Status.DRAFT).count(),
                'inactive': all_products.filter(status=Product.Status.INACTIVE).count(),
                'low_stock': all_products.filter(
                    inventory__quantity__gt=0,
                    inventory__quantity__lte=F('inventory__low_stock_threshold'),
                ).count(),
                'out_of_stock': all_products.filter(
                    Q(inventory__quantity=0) | Q(status=Product.Status.OUT_OF_STOCK)
                ).count(),
            },
        })
        return context


class VendorProductCreateView(VendorRequiredMixin, CreateView):
    """
    Complete product creation view supporting basic details, pricing with
    live discount calculation, inventory stock tracking, and multi-image uploads.
    """

    model = Product
    form_class = VendorProductForm
    template_name = 'vendors/products/product_form.html'

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs['vendor'] = self.request.user.vendor_profile
        return kwargs

    def form_valid(self, form):
        vendor = self.request.user.vendor_profile
        product = form.save(commit=False)
        product.vendor = vendor

        # Auto-generate unique SKU if omitted
        if not product.sku:
            prefix = (vendor.vendor_id or 'VEND')[:4].upper()
            sku_candidate = f'{prefix}-{uuid.uuid4().hex[:6].upper()}'
            while Product.objects.filter(sku=sku_candidate).exists():
                sku_candidate = f'{prefix}-{uuid.uuid4().hex[:6].upper()}'
            product.sku = sku_candidate

        # Generate unique slug
        base_slug = slugify(product.name) or 'product'
        slug_candidate = base_slug
        counter = 1
        while Product.objects.filter(slug=slug_candidate).exists():
            slug_candidate = f'{base_slug}-{counter}'
            counter += 1
        product.slug = slug_candidate

        # Set published_at if active
        if product.status == Product.Status.ACTIVE and not product.published_at:
            product.published_at = timezone.now()

        product.save()

        # Create Inventory record
        initial_qty = form.cleaned_data.get('quantity', 0)
        low_threshold = form.cleaned_data.get('low_stock_threshold', 10)
        Inventory.objects.create(
            product=product,
            quantity=initial_qty,
            low_stock_threshold=low_threshold,
        )

        # Handle uploaded images
        images = self.request.FILES.getlist('images')
        primary_idx_str = self.request.POST.get('primary_image_index', '0')
        try:
            primary_idx = int(primary_idx_str)
        except (ValueError, TypeError):
            primary_idx = 0

        for idx, img_file in enumerate(images):
            ProductImage.objects.create(
                product=product,
                image=img_file,
                alt_text=f'{product.name} photo {idx + 1}',
                is_primary=(idx == primary_idx),
                sort_order=idx,
            )

        messages.success(
            self.request,
            _('Product "%(name)s" (SKU: %(sku)s) was successfully created.')
            % {'name': product.name, 'sku': product.sku},
        )

        if 'save_and_add_another' in self.request.POST:
            return redirect('vendors:product_create')
        return redirect('vendors:product_list')

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['page_title'] = _('Add New Product | Vendor Portal')
        context['is_edit'] = False
        return context


class VendorProductUpdateView(VendorRequiredMixin, UpdateView):
    """
    Product update view allowing vendors to edit product specifications,
    pricing, discount levels, stock inventory, and manage product photos.
    """

    model = Product
    form_class = VendorProductForm
    template_name = 'vendors/products/product_form.html'
    context_object_name = 'product'

    def get_queryset(self):
        # Strict vendor ownership
        return Product.objects.filter(vendor=self.request.user.vendor_profile)

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs['vendor'] = self.request.user.vendor_profile
        return kwargs

    def form_valid(self, form):
        product = form.save(commit=False)

        if product.status == Product.Status.ACTIVE and not product.published_at:
            product.published_at = timezone.now()

        product.save()

        # Update Inventory
        qty = form.cleaned_data.get('quantity', 0)
        threshold = form.cleaned_data.get('low_stock_threshold', 10)
        inventory, created = Inventory.objects.get_or_create(product=product)
        inventory.quantity = qty
        inventory.low_stock_threshold = threshold
        inventory.save()

        # Handle existing images deletion
        delete_ids = self.request.POST.getlist('delete_images')
        if delete_ids:
            product.images.filter(id__in=delete_ids).delete()

        # Handle existing image primary designation
        primary_existing_id = self.request.POST.get('primary_existing_image')
        if primary_existing_id:
            product.images.update(is_primary=False)
            product.images.filter(id=primary_existing_id).update(is_primary=True)

        # Handle new image uploads
        new_images = self.request.FILES.getlist('images')
        curr_count = product.images.count()
        new_primary_idx_str = self.request.POST.get('primary_image_index')

        for idx, img_file in enumerate(new_images):
            is_pri = False
            if not primary_existing_id and new_primary_idx_str == str(idx):
                is_pri = True
                product.images.update(is_primary=False)
            elif curr_count == 0 and idx == 0:
                is_pri = True

            ProductImage.objects.create(
                product=product,
                image=img_file,
                alt_text=f'{product.name} photo {curr_count + idx + 1}',
                is_primary=is_pri,
                sort_order=curr_count + idx,
            )

        # Ensure at least one image is primary if images exist
        if product.images.exists() and not product.images.filter(is_primary=True).exists():
            first_img = product.images.first()
            first_img.is_primary = True
            first_img.save(update_fields=['is_primary'])

        messages.success(
            self.request,
            _('Product "%(name)s" updated successfully.') % {'name': product.name},
        )
        return redirect('vendors:product_list')

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['page_title'] = _('Edit Product: %(name)s') % {'name': self.object.name}
        context['is_edit'] = True
        context['existing_images'] = self.object.images.all().order_by('sort_order', 'id')
        return context


class VendorProductDeleteView(VendorRequiredMixin, View):
    """Safe post-only product deletion scoped to authenticated vendor."""

    def post(self, request, pk, *args, **kwargs):
        vendor = request.user.vendor_profile
        product = get_object_or_404(Product, pk=pk, vendor=vendor)
        product_name = product.name
        product.delete()
        messages.success(
            request,
            _('Product "%(name)s" was successfully removed from your store.') % {'name': product_name},
        )
        return redirect('vendors:product_list')


class VendorProductToggleStatusView(VendorRequiredMixin, View):
    """Quickly toggle product active / inactive status."""

    def post(self, request, pk, *args, **kwargs):
        vendor = request.user.vendor_profile
        product = get_object_or_404(Product, pk=pk, vendor=vendor)

        if product.status == Product.Status.ACTIVE:
            product.status = Product.Status.INACTIVE
        else:
            product.status = Product.Status.ACTIVE
            if not product.published_at:
                product.published_at = timezone.now()

        product.save(update_fields=['status', 'published_at'])

        if request.headers.get('x-requested-with') == 'XMLHttpRequest':
            return JsonResponse({
                'success': True,
                'status': product.status,
                'status_display': product.get_status_display(),
                'is_active': product.status == Product.Status.ACTIVE,
            })

        messages.success(
            request,
            _('Product "%(name)s" is now %(status)s.')
            % {'name': product.name, 'status': product.get_status_display()},
        )
        return redirect('vendors:product_list')


class VendorProductQuickUpdateView(VendorRequiredMixin, View):
    """
    AJAX / inline quick price, discount, or stock update from product table.
    """

    def post(self, request, pk, *args, **kwargs):
        vendor = request.user.vendor_profile
        product = get_object_or_404(Product, pk=pk, vendor=vendor)

        price = request.POST.get('price')
        compare_at_price = request.POST.get('compare_at_price')
        quantity = request.POST.get('quantity')

        if price:
            try:
                product.price = Decimal(price)
            except Exception:
                return JsonResponse({'success': False, 'error': 'Invalid price'}, status=400)

        if compare_at_price:
            try:
                product.compare_at_price = Decimal(compare_at_price)
            except Exception:
                return JsonResponse({'success': False, 'error': 'Invalid regular price'}, status=400)

        product.save(update_fields=['price', 'compare_at_price'])

        if quantity is not None:
            try:
                inventory, created = Inventory.objects.get_or_create(product=product)
                inventory.quantity = max(0, int(quantity))
                inventory.save(update_fields=['quantity'])
            except Exception:
                return JsonResponse({'success': False, 'error': 'Invalid quantity'}, status=400)

        if request.headers.get('x-requested-with') == 'XMLHttpRequest':
            return JsonResponse({
                'success': True,
                'price': str(product.price),
                'compare_at_price': str(product.compare_at_price or product.price),
                'quantity': product.inventory.quantity if hasattr(product, 'inventory') else 0,
            })

        messages.success(request, _('Product updated successfully.'))
        return redirect('vendors:product_list')


class VendorInventoryListView(VendorRequiredMixin, ListView):
    """
    Inventory management view displaying stock quantities, low-stock thresholds,
    out-of-stock indicators, and fast inline stock adjustment capabilities.
    """

    model = Inventory
    template_name = 'vendors/inventory.html'
    context_object_name = 'inventories'
    paginate_by = 20

    def get_queryset(self):
        vendor = self.request.user.vendor_profile
        queryset = (
            Inventory.objects.filter(product__vendor=vendor)
            .select_related('product', 'product__category')
            .prefetch_related('product__images')
        )

        search = self.request.GET.get('search', '').strip()
        if search:
            queryset = queryset.filter(
                Q(product__name__icontains=search) | Q(product__sku__icontains=search)
            )

        filter_status = self.request.GET.get('filter', '').strip()
        if filter_status == 'out_of_stock':
            queryset = queryset.filter(Q(quantity=0) | Q(product__status=Product.Status.OUT_OF_STOCK))
        elif filter_status == 'low_stock':
            queryset = queryset.filter(
                quantity__gt=0,
                quantity__lte=F('low_stock_threshold'),
            )
        elif filter_status == 'in_stock':
            queryset = queryset.filter(
                quantity__gt=F('low_stock_threshold')
            ).exclude(product__status=Product.Status.OUT_OF_STOCK)

        return queryset.order_by('quantity', 'product__name')

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        vendor = self.request.user.vendor_profile

        all_inv = Inventory.objects.filter(product__vendor=vendor)
        total_units = all_inv.aggregate(total=Sum('quantity'))['total'] or 0
        low_stock_count = all_inv.filter(
            quantity__gt=0, quantity__lte=F('low_stock_threshold')
        ).count()
        out_of_stock_count = all_inv.filter(
            Q(quantity=0) | Q(product__status=Product.Status.OUT_OF_STOCK)
        ).count()
        in_stock_count = all_inv.filter(quantity__gt=F('low_stock_threshold')).count()

        context.update({
            'page_title': _('Inventory & Stock Management | Vendor Portal'),
            'current_filter': self.request.GET.get('filter', '').strip(),
            'current_search': self.request.GET.get('search', '').strip(),
            'counts': {
                'total_skus': all_inv.count(),
                'total_units': total_units,
                'in_stock': in_stock_count,
                'low_stock': low_stock_count,
                'out_of_stock': out_of_stock_count,
            },
        })
        return context


class VendorInventoryUpdateView(VendorRequiredMixin, View):
    """
    Atomic inventory quantity and threshold update.
    Synchronizes product status when stock transitions to or from zero.
    """

    def post(self, request, pk, *args, **kwargs):
        vendor = request.user.vendor_profile

        with transaction.atomic():
            inventory = get_object_or_404(
                Inventory.objects.select_for_update(),
                pk=pk,
                product__vendor=vendor,
            )
            raw_qty = request.POST.get('quantity')
            raw_threshold = request.POST.get('low_stock_threshold')

            if raw_qty is not None:
                try:
                    inventory.quantity = max(0, int(raw_qty))
                except (ValueError, TypeError):
                    pass

            if raw_threshold is not None:
                try:
                    inventory.low_stock_threshold = max(0, int(raw_threshold))
                except (ValueError, TypeError):
                    pass

            inventory.save()

            # Synchronize product status if transitioning
            product = inventory.product
            if inventory.quantity == 0 and product.status == Product.Status.ACTIVE:
                product.status = Product.Status.OUT_OF_STOCK
                product.save(update_fields=['status'])
            elif inventory.quantity > 0 and product.status == Product.Status.OUT_OF_STOCK:
                product.status = Product.Status.ACTIVE
                product.save(update_fields=['status'])

        if request.headers.get('x-requested-with') == 'XMLHttpRequest':
            return JsonResponse({
                'success': True,
                'quantity': inventory.quantity,
                'low_stock_threshold': inventory.low_stock_threshold,
                'is_low_stock': inventory.is_low_stock,
                'is_out_of_stock': inventory.is_out_of_stock,
                'product_status': product.status,
            })

        messages.success(
            request,
            _('Stock updated for "%(name)s".') % {'name': product.name},
        )
        return redirect('vendors:inventory_list')


class VendorAnalyticsView(VendorRequiredMixin, TemplateView):
    """
    Vendor sales analytics dashboard providing revenue breakdown, order volume,
    top product categories, and fulfillment statistics.
    """

    template_name = 'vendors/analytics.html'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        vendor = self.request.user.vendor_profile

        vendor_items = OrderItem.objects.filter(vendor=vendor)
        vendor_orders = Order.objects.filter(items__vendor=vendor).distinct()

        # Overall revenue & volume
        totals = vendor_items.filter(~Q(status=OrderItem.Status.CANCELLED)).aggregate(
            revenue=Sum('total_price'),
            items_sold=Sum('quantity'),
        )
        total_revenue = totals['revenue'] or Decimal('0.00')
        items_sold = totals['items_sold'] or 0
        total_orders = vendor_orders.count()
        aov = (total_revenue / total_orders) if total_orders > 0 else Decimal('0.00')

        # Status distribution
        status_counts = vendor_items.values('status').annotate(count=Count('id'))
        status_map = {sc['status']: sc['count'] for sc in status_counts}

        # Top product categories by revenue
        category_sales = list(
            vendor_items.filter(~Q(status=OrderItem.Status.CANCELLED))
            .values('product__category__name')
            .annotate(revenue=Sum('total_price'), units=Sum('quantity'))
            .order_by('-revenue')[:6]
        )

        context.update({
            'page_title': _('Sales Analytics | Vendor Portal'),
            'vendor': vendor,
            'total_revenue': total_revenue,
            'items_sold': items_sold,
            'total_orders': total_orders,
            'aov': aov,
            'status_map': status_map,
            'category_sales': category_sales,
        })
        return context


class VendorReportsView(VendorRequiredMixin, TemplateView):
    """
    Vendor reporting hub for sales summaries, inventory health,
    and order fulfillment reports.
    """

    template_name = 'vendors/reports.html'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        vendor = self.request.user.vendor_profile

        products = Product.objects.filter(vendor=vendor)
        vendor_items = OrderItem.objects.filter(vendor=vendor)

        context.update({
            'page_title': _('Business Reports | Vendor Portal'),
            'vendor': vendor,
            'product_count': products.count(),
            'active_count': products.filter(status=Product.Status.ACTIVE).count(),
            'low_stock_count': products.filter(
                inventory__quantity__gt=0,
                inventory__quantity__lte=F('inventory__low_stock_threshold'),
            ).count(),
            'total_items_sold': vendor_items.filter(~Q(status=OrderItem.Status.CANCELLED)).aggregate(s=Sum('quantity'))['s'] or 0,
            'total_revenue': vendor_items.filter(~Q(status=OrderItem.Status.CANCELLED)).aggregate(r=Sum('total_price'))['r'] or Decimal('0.00'),
        })
        return context


class VendorUpdateView(VendorRequiredMixin, UpdateView):
    """Vendor self-service profile and store settings update."""

    model = VendorProfile
    form_class = VendorProfileForm
    template_name = 'vendors/profile_edit.html'

    def get_object(self, queryset=None):
        return self.request.user.vendor_profile

    def get_success_url(self):
        return reverse('vendors:profile')

    def form_valid(self, form):
        messages.success(self.request, _('Your store profile has been updated successfully.'))
        return super().form_valid(form)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['page_title'] = _('Store Settings & Profile | Vendor Portal')
        return context


class VendorProfileView(VendorRequiredMixin, DetailView):
    """Vendor self-service store profile overview."""

    model = VendorProfile
    template_name = 'vendors/profile.html'
    context_object_name = 'vendor'

    def get_object(self, queryset=None):
        return self.request.user.vendor_profile

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['page_title'] = _('Store Profile | Vendor Portal')
        return context
