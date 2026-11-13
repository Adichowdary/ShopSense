"""
Forms for ShopSense Vendors app.
"""

from decimal import Decimal, ROUND_HALF_UP
import uuid

from django import forms
from django.utils.text import slugify
from django.utils.translation import gettext_lazy as _

from catalog.models import Category, Inventory, Product, ProductImage
from .models import VendorApplication, VendorProfile


class VendorApplicationForm(forms.ModelForm):
    """Form for vendor onboarding application."""

    class Meta:
        model = VendorApplication
        fields = [
            'business_name',
            'business_description',
            'contact_email',
            'contact_phone',
            'business_address',
            'city',
            'state',
            'postal_code',
            'country',
            'tax_id',
            'website',
            'logo',
            'banner',
        ]
        widgets = {
            'business_name': forms.TextInput(attrs={
                'class': 'form-input',
                'placeholder': 'Enter your business name',
                'required': True,
            }),
            'business_description': forms.Textarea(attrs={
                'class': 'form-textarea',
                'placeholder': 'Describe your business, products, and services',
                'rows': 4,
            }),
            'contact_email': forms.EmailInput(attrs={
                'class': 'form-input',
                'placeholder': 'contact@yourbusiness.com',
                'required': True,
            }),
            'contact_phone': forms.TextInput(attrs={
                'class': 'form-input',
                'placeholder': '+91 98765 43210',
            }),
            'business_address': forms.Textarea(attrs={
                'class': 'form-textarea',
                'placeholder': 'Full business address',
                'rows': 3,
            }),
            'city': forms.TextInput(attrs={
                'class': 'form-input',
                'placeholder': 'City',
                'required': True,
            }),
            'state': forms.TextInput(attrs={
                'class': 'form-input',
                'placeholder': 'State/Province',
                'required': True,
            }),
            'postal_code': forms.TextInput(attrs={
                'class': 'form-input',
                'placeholder': 'Postal/ZIP Code',
                'required': True,
            }),
            'country': forms.TextInput(attrs={
                'class': 'form-input',
                'placeholder': 'Country',
                'required': True,
            }),
            'tax_id': forms.TextInput(attrs={
                'class': 'form-input',
                'placeholder': 'GST/PAN Number',
                'required': True,
            }),
            'website': forms.URLInput(attrs={
                'class': 'form-input',
                'placeholder': 'https://www.yourbusiness.com',
            }),
            'logo': forms.FileInput(attrs={
                'class': 'form-file-input',
                'accept': 'image/*',
            }),
            'banner': forms.FileInput(attrs={
                'class': 'form-file-input',
                'accept': 'image/*',
            }),
        }

    def clean_contact_email(self):
        email = self.cleaned_data['contact_email'].lower()
        # Check if there's already a pending application with this email
        if VendorApplication.objects.filter(
            contact_email__iexact=email,
            status__in=[VendorApplication.Status.PENDING, VendorApplication.Status.MORE_INFO]
        ).exists():
            raise forms.ValidationError(
                _('There is already a pending application with this email address.')
            )
        return email


class VendorProfileForm(forms.ModelForm):
    """Form for updating vendor profile."""

    class Meta:
        model = VendorProfile
        fields = [
            'business_name',
            'business_description',
            'contact_email',
            'contact_phone',
            'business_address',
            'city',
            'state',
            'postal_code',
            'country',
            'tax_id',
            'website',
            'logo',
            'banner',
        ]
        widgets = {
            'business_name': forms.TextInput(attrs={'class': 'form-input'}),
            'business_description': forms.Textarea(attrs={'class': 'form-textarea', 'rows': 4}),
            'contact_email': forms.EmailInput(attrs={'class': 'form-input'}),
            'contact_phone': forms.TextInput(attrs={'class': 'form-input'}),
            'business_address': forms.Textarea(attrs={'class': 'form-textarea', 'rows': 3}),
            'city': forms.TextInput(attrs={'class': 'form-input'}),
            'state': forms.TextInput(attrs={'class': 'form-input'}),
            'postal_code': forms.TextInput(attrs={'class': 'form-input'}),
            'country': forms.TextInput(attrs={'class': 'form-input'}),
            'tax_id': forms.TextInput(attrs={'class': 'form-input'}),
            'website': forms.URLInput(attrs={'class': 'form-input'}),
            'logo': forms.FileInput(attrs={'class': 'form-file-input', 'accept': 'image/*'}),
            'banner': forms.FileInput(attrs={'class': 'form-file-input', 'accept': 'image/*'}),
        }


class AdminVendorActionForm(forms.Form):
    """Form for admin actions on vendor applications."""

    ACTION_CHOICES = [
        ('approve', _('Approve')),
        ('reject', _('Reject')),
        ('more_info', _('Request More Information')),
    ]

    action = forms.ChoiceField(
        choices=ACTION_CHOICES,
        widget=forms.RadioSelect(attrs={'class': 'form-radio'}),
    )
    notes = forms.CharField(
        label=_('Admin Notes'),
        required=False,
        widget=forms.Textarea(attrs={
            'class': 'form-textarea',
            'placeholder': 'Optional notes for the vendor...',
            'rows': 3,
        }),
    )


class MultipleFileInput(forms.ClearableFileInput):
    allow_multiple_selected = True


class MultipleFileField(forms.FileField):
    def __init__(self, *args, **kwargs):
        kwargs.setdefault('widget', MultipleFileInput(attrs={
            'class': 'form-file-input',
            'multiple': True,
            'accept': 'image/*',
            'id': 'id_product_images',
        }))
        super().__init__(*args, **kwargs)

    def clean(self, data, initial=None):
        single_file_clean = super().clean
        if isinstance(data, (list, tuple)):
            result = [single_file_clean(d, initial) for d in data]
        else:
            result = single_file_clean(data, initial)
        return result


class VendorProductForm(forms.ModelForm):
    """
    Form for vendors to create and edit products with pricing,
    discount calculation, inventory levels, and image uploads.
    """

    quantity = forms.IntegerField(
        label=_('Stock Quantity'),
        min_value=0,
        initial=10,
        required=True,
        widget=forms.NumberInput(attrs={
            'class': 'form-input',
            'placeholder': 'e.g. 50',
            'id': 'id_quantity',
        }),
    )
    low_stock_threshold = forms.IntegerField(
        label=_('Low-Stock Alert Threshold'),
        min_value=0,
        initial=10,
        required=False,
        widget=forms.NumberInput(attrs={
            'class': 'form-input',
            'placeholder': 'e.g. 10',
            'id': 'id_low_stock_threshold',
        }),
    )
    discount_percentage = forms.DecimalField(
        label=_('Discount Percentage (%)'),
        min_value=Decimal('0.00'),
        max_value=Decimal('99.99'),
        decimal_places=2,
        required=False,
        widget=forms.NumberInput(attrs={
            'class': 'form-input',
            'placeholder': '0.00',
            'step': '0.1',
            'id': 'id_discount_percentage',
        }),
    )
    images = MultipleFileField(
        label=_('Product Images'),
        required=False,
    )

    class Meta:
        model = Product
        fields = [
            'name',
            'category',
            'sku',
            'compare_at_price',
            'price',
            'cost_price',
            'description',
            'short_description',
            'status',
            'is_featured',
        ]
        widgets = {
            'name': forms.TextInput(attrs={
                'class': 'form-input',
                'placeholder': 'e.g. Premium Wireless Noise-Cancelling Headphones',
                'id': 'id_name',
                'required': True,
            }),
            'category': forms.Select(attrs={
                'class': 'form-select',
                'id': 'id_category',
                'required': True,
            }),
            'sku': forms.TextInput(attrs={
                'class': 'form-input',
                'placeholder': 'Leave blank to auto-generate SKU',
                'id': 'id_sku',
            }),
            'compare_at_price': forms.NumberInput(attrs={
                'class': 'form-input',
                'placeholder': '0.00',
                'step': '0.01',
                'id': 'id_compare_at_price',
            }),
            'price': forms.NumberInput(attrs={
                'class': 'form-input',
                'placeholder': '0.00',
                'step': '0.01',
                'id': 'id_price',
                'required': True,
            }),
            'cost_price': forms.NumberInput(attrs={
                'class': 'form-input',
                'placeholder': 'Optional internal cost price',
                'step': '0.01',
                'id': 'id_cost_price',
            }),
            'description': forms.Textarea(attrs={
                'class': 'form-textarea',
                'rows': 5,
                'placeholder': 'Full product specifications, material details, warranty, dimensions, and instructions...',
                'id': 'id_description',
                'required': True,
            }),
            'short_description': forms.Textarea(attrs={
                'class': 'form-textarea',
                'rows': 2,
                'placeholder': 'Short summary shown in search cards & social shares (optional)',
                'id': 'id_short_description',
            }),
            'status': forms.Select(attrs={
                'class': 'form-select',
                'id': 'id_status',
            }),
            'is_featured': forms.CheckboxInput(attrs={
                'class': 'form-checkbox-input',
                'id': 'id_is_featured',
            }),
        }

    def __init__(self, *args, vendor=None, **kwargs):
        self.vendor = vendor
        super().__init__(*args, **kwargs)

        # SKU can be left blank for automatic generation
        self.fields['sku'].required = False
        self.fields['status'].required = False
        if not (self.instance and self.instance.pk):
            self.fields['status'].initial = Product.Status.ACTIVE

        # Restrict category dropdown to active categories
        self.fields['category'].queryset = Category.objects.filter(is_active=True).order_by('name')

        # Populate inventory and discount if editing an existing product
        if self.instance and self.instance.pk:
            if hasattr(self.instance, 'inventory'):
                self.fields['quantity'].initial = self.instance.inventory.quantity
                self.fields['low_stock_threshold'].initial = self.instance.inventory.low_stock_threshold
            else:
                self.fields['quantity'].initial = 0
                self.fields['low_stock_threshold'].initial = 10

            if self.instance.compare_at_price and self.instance.price:
                if self.instance.compare_at_price > self.instance.price:
                    diff = self.instance.compare_at_price - self.instance.price
                    pct = (diff / self.instance.compare_at_price) * Decimal('100.00')
                    self.fields['discount_percentage'].initial = pct.quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)

    def clean_sku(self):
        sku = self.cleaned_data.get('sku', '').strip()
        if not sku:
            return ''

        # Check uniqueness excluding current instance
        qs = Product.objects.filter(sku__iexact=sku)
        if self.instance and self.instance.pk:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise forms.ValidationError(_('A product with this SKU already exists.'))
        return sku

    def clean(self):
        cleaned_data = super().clean()
        price = cleaned_data.get('price')
        compare_at_price = cleaned_data.get('compare_at_price')
        discount_percentage = cleaned_data.get('discount_percentage')

        if price is not None and price < Decimal('0.00'):
            self.add_error('price', _('Selling price cannot be negative.'))

        # Handle price vs regular price and discount
        if compare_at_price is not None and compare_at_price > Decimal('0.00'):
            if discount_percentage is not None and discount_percentage > Decimal('0.00'):
                # Calculate selling price from regular price and discount percentage
                calc_discount = (compare_at_price * discount_percentage / Decimal('100.00'))
                calc_price = (compare_at_price - calc_discount).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)
                if not price or abs(price - calc_price) > Decimal('0.05'):
                    cleaned_data['price'] = calc_price
            elif price is not None:
                if compare_at_price > price:
                    diff = compare_at_price - price
                    cleaned_data['discount_percentage'] = ((diff / compare_at_price) * Decimal('100.00')).quantize(
                        Decimal('0.01'), rounding=ROUND_HALF_UP
                    )
                elif compare_at_price < price:
                    cleaned_data['compare_at_price'] = price
                    cleaned_data['discount_percentage'] = Decimal('0.00')
        elif price is not None:
            # If regular price wasn't specified, default regular price = selling price
            cleaned_data['compare_at_price'] = price
            cleaned_data['discount_percentage'] = Decimal('0.00')

        if not cleaned_data.get('status'):
            cleaned_data['status'] = Product.Status.ACTIVE

        return cleaned_data


class VendorInventoryUpdateForm(forms.ModelForm):
    """Form to quickly adjust stock quantities and low-stock threshold."""

    class Meta:
        model = Inventory
        fields = ['quantity', 'low_stock_threshold']
        widgets = {
            'quantity': forms.NumberInput(attrs={'class': 'form-input', 'min': '0'}),
            'low_stock_threshold': forms.NumberInput(attrs={'class': 'form-input', 'min': '0'}),
        }
