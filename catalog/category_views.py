"""
Admin Category Management views for ShopSense Dashboard.
"""

from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin, UserPassesTestMixin
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse_lazy
from django.utils.translation import gettext_lazy as _
from django.views import View
from django.views.generic import CreateView, DetailView, ListView, UpdateView

from .forms import CategoryForm
from .models import Category


class AdminCategoryRequiredMixin(UserPassesTestMixin):
    """Restrict category management strictly to authorized administrators."""

    def test_func(self):
        return (
            self.request.user.is_authenticated
            and hasattr(self.request.user, 'can_access_admin_dashboard')
            and self.request.user.can_access_admin_dashboard()
        )

    def handle_no_permission(self):
        messages.error(self.request, _('Only administrators can manage categories.'))
        if self.request.user.is_authenticated:
            return redirect('accounts:profile')
        return redirect('accounts:login')


class AdminCategoryListView(LoginRequiredMixin, AdminCategoryRequiredMixin, ListView):
    """Paginated category listing with search, status filter, and product counts."""

    model = Category
    template_name = 'dashboard/categories/list.html'
    context_object_name = 'categories'
    paginate_by = 15

    def get_queryset(self):
        qs = Category.objects.select_related('parent').annotate(
            product_count=Count('products', distinct=True),
            children_count=Count('children', distinct=True),
        )
        search = (self.request.GET.get('search') or '').strip()
        if search:
            qs = qs.filter(
                Q(name__icontains=search)
                | Q(slug__icontains=search)
                | Q(description__icontains=search)
            )
        status = (self.request.GET.get('status') or '').strip()
        if status == 'active':
            qs = qs.filter(is_active=True)
        elif status == 'inactive':
            qs = qs.filter(is_active=False)

        parent_filter = (self.request.GET.get('parent') or '').strip()
        if parent_filter == 'root':
            qs = qs.filter(parent__isnull=True)
        elif parent_filter.isdigit():
            qs = qs.filter(parent_id=int(parent_filter))

        return qs.order_by('sort_order', 'name')

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['page_title'] = _('Categories')
        context['search_query'] = (self.request.GET.get('search') or '').strip()
        context['current_status'] = (self.request.GET.get('status') or '').strip()
        context['current_parent'] = (self.request.GET.get('parent') or '').strip()
        context['parent_categories'] = Category.objects.filter(parent__isnull=True).order_by('name')
        context['total_categories'] = Category.objects.count()
        context['active_categories'] = Category.objects.filter(is_active=True).count()
        return context


class AdminCategoryCreateView(LoginRequiredMixin, AdminCategoryRequiredMixin, CreateView):
    """Create a new product category."""

    model = Category
    form_class = CategoryForm
    template_name = 'dashboard/categories/form.html'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['page_title'] = _('Add Category')
        context['is_edit'] = False
        return context

    def form_valid(self, form):
        response = super().form_valid(form)
        messages.success(
            self.request,
            _('Category "%(name)s" created successfully.') % {'name': self.object.name},
        )
        return response

    def get_success_url(self):
        return reverse_lazy('dashboard:category_detail', kwargs={'pk': self.object.pk})


class AdminCategoryDetailView(LoginRequiredMixin, AdminCategoryRequiredMixin, DetailView):
    """Category detail view with linked products and deactivation/delete controls."""

    model = Category
    template_name = 'dashboard/categories/detail.html'
    context_object_name = 'category'

    def get_queryset(self):
        return Category.objects.select_related('parent').annotate(
            product_count=Count('products', distinct=True),
            children_count=Count('children', distinct=True),
        )

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['page_title'] = self.object.name
        context['subcategories'] = self.object.children.annotate(
            product_count=Count('products', distinct=True)
        ).order_by('sort_order', 'name')
        context['linked_products'] = self.object.products.select_related('vendor').order_by('-created_at')[:20]
        return context


class AdminCategoryUpdateView(LoginRequiredMixin, AdminCategoryRequiredMixin, UpdateView):
    """Edit an existing category."""

    model = Category
    form_class = CategoryForm
    template_name = 'dashboard/categories/form.html'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['page_title'] = _('Edit Category: %(name)s') % {'name': self.object.name}
        context['is_edit'] = True
        return context

    def form_valid(self, form):
        response = super().form_valid(form)
        messages.success(
            self.request,
            _('Category "%(name)s" updated successfully.') % {'name': self.object.name},
        )
        return response

    def get_success_url(self):
        return reverse_lazy('dashboard:category_detail', kwargs={'pk': self.object.pk})


class AdminCategoryToggleStatusView(LoginRequiredMixin, AdminCategoryRequiredMixin, View):
    """Safely activate or deactivate a category via POST."""

    def post(self, request, pk):
        category = get_object_or_404(Category, pk=pk)
        category.is_active = not category.is_active
        category.save(update_fields=['is_active', 'updated_at'])
        if category.is_active:
            messages.success(request, _('Category "%(name)s" is now active.') % {'name': category.name})
        else:
            messages.success(request, _('Category "%(name)s" has been deactivated.') % {'name': category.name})
        next_url = request.POST.get('next')
        if next_url and next_url.startswith('/dashboard/categories'):
            return redirect(next_url)
        return redirect('dashboard:category_detail', pk=category.pk)


class AdminCategoryDeleteView(LoginRequiredMixin, AdminCategoryRequiredMixin, View):
    """Delete a category only if it has no linked products or subcategories."""

    def post(self, request, pk):
        category = get_object_or_404(Category, pk=pk)
        product_count = category.products.count()
        children_count = category.children.count()
        if product_count > 0 or children_count > 0:
            messages.error(
                request,
                _(
                    'Cannot delete "%(name)s" because it has %(products)d linked product(s) and '
                    '%(children)d subcategory(ies). Please deactivate it instead.'
                ) % {
                    'name': category.name,
                    'products': product_count,
                    'children': children_count,
                },
            )
            return redirect('dashboard:category_detail', pk=category.pk)

        name = category.name
        category.delete()
        messages.success(request, _('Category "%(name)s" deleted.') % {'name': name})
        return redirect('dashboard:category_list')
