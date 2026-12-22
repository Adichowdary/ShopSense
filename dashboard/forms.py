"""
Forms for ShopSense Admin Settings.
"""

from django import forms
from django.utils.translation import gettext_lazy as _

from accounts.models import CustomerAccountSettings
from accounts.seasonal_service import _is_valid_mmdd, get_effective_calendar
from catalog.forms import ALLOWED_IMAGE_EXTENSIONS, MAX_IMAGE_SIZE_BYTES, MAX_IMAGE_SIZE_MB
from .models import SiteSettings


class SiteSettingsForm(forms.ModelForm):
    """Form for configuring non-secret marketplace, store, customer, notification, and seasonal settings."""

    default_season = forms.ChoiceField(
        label=_('Default fallback season'),
        choices=CustomerAccountSettings.Season.choices,
        required=False,
        widget=forms.Select(attrs={'class': 'form-select'}),
    )
    default_animation_effect = forms.ChoiceField(
        label=_('Default animation effect'),
        choices=CustomerAccountSettings.AnimationEffect.choices,
        required=False,
        widget=forms.Select(attrs={'class': 'form-select'}),
    )
    spring_start = forms.CharField(label=_('Spring start (MM-DD)'), max_length=5, required=False, widget=forms.TextInput(attrs={'class': 'form-input', 'placeholder': '02-01'}))
    spring_end = forms.CharField(label=_('Spring end (MM-DD)'), max_length=5, required=False, widget=forms.TextInput(attrs={'class': 'form-input', 'placeholder': '03-31'}))
    summer_start = forms.CharField(label=_('Summer start (MM-DD)'), max_length=5, required=False, widget=forms.TextInput(attrs={'class': 'form-input', 'placeholder': '04-01'}))
    summer_end = forms.CharField(label=_('Summer end (MM-DD)'), max_length=5, required=False, widget=forms.TextInput(attrs={'class': 'form-input', 'placeholder': '06-30'}))
    monsoon_start = forms.CharField(label=_('Monsoon start (MM-DD)'), max_length=5, required=False, widget=forms.TextInput(attrs={'class': 'form-input', 'placeholder': '07-01'}))
    monsoon_end = forms.CharField(label=_('Monsoon end (MM-DD)'), max_length=5, required=False, widget=forms.TextInput(attrs={'class': 'form-input', 'placeholder': '09-30'}))
    autumn_start = forms.CharField(label=_('Autumn start (MM-DD)'), max_length=5, required=False, widget=forms.TextInput(attrs={'class': 'form-input', 'placeholder': '10-01'}))
    autumn_end = forms.CharField(label=_('Autumn end (MM-DD)'), max_length=5, required=False, widget=forms.TextInput(attrs={'class': 'form-input', 'placeholder': '11-30'}))
    winter_start = forms.CharField(label=_('Winter start (MM-DD)'), max_length=5, required=False, widget=forms.TextInput(attrs={'class': 'form-input', 'placeholder': '12-01'}))
    winter_end = forms.CharField(label=_('Winter end (MM-DD)'), max_length=5, required=False, widget=forms.TextInput(attrs={'class': 'form-input', 'placeholder': '01-31'}))

    class Meta:
        model = SiteSettings
        fields = [
            'store_name',
            'store_description',
            'contact_email',
            'contact_phone',
            'store_logo',
            'default_currency',
            'tax_rate_percent',
            'shipping_flat_rate',
            'free_shipping_threshold',
            'auto_confirm_orders',
            'allow_order_cancellation',
            'low_stock_threshold',
            'allow_backorders',
            'allow_customer_registration',
            'require_delivery_address_checkout',
            'allow_account_deletion_requests',
            'enable_email_notifications',
            'notify_admin_new_order',
            'notify_vendor_new_order',
            'notify_low_stock_alerts',
            'seasonal_experience_enabled',
            'default_season',
            'default_animation_effect',
        ]
        widgets = {
            'store_name': forms.TextInput(attrs={'class': 'form-input'}),
            'store_description': forms.Textarea(attrs={'class': 'form-textarea', 'rows': 3}),
            'contact_email': forms.EmailInput(attrs={'class': 'form-input'}),
            'contact_phone': forms.TextInput(attrs={'class': 'form-input', 'placeholder': '+91 ...'}),
            'store_logo': forms.ClearableFileInput(
                attrs={'class': 'form-input', 'accept': 'image/jpeg,image/png,image/webp,image/gif'}
            ),
            'default_currency': forms.Select(attrs={'class': 'form-select'}),
            'tax_rate_percent': forms.NumberInput(attrs={'class': 'form-input', 'step': '0.01', 'min': '0', 'max': '100'}),
            'shipping_flat_rate': forms.NumberInput(attrs={'class': 'form-input', 'step': '0.01', 'min': '0'}),
            'free_shipping_threshold': forms.NumberInput(attrs={'class': 'form-input', 'step': '0.01', 'min': '0'}),
            'low_stock_threshold': forms.NumberInput(attrs={'class': 'form-input', 'min': '1'}),
            'auto_confirm_orders': forms.CheckboxInput(attrs={'class': 'form-checkbox'}),
            'allow_order_cancellation': forms.CheckboxInput(attrs={'class': 'form-checkbox'}),
            'allow_backorders': forms.CheckboxInput(attrs={'class': 'form-checkbox'}),
            'allow_customer_registration': forms.CheckboxInput(attrs={'class': 'form-checkbox'}),
            'require_delivery_address_checkout': forms.CheckboxInput(attrs={'class': 'form-checkbox'}),
            'allow_account_deletion_requests': forms.CheckboxInput(attrs={'class': 'form-checkbox'}),
            'enable_email_notifications': forms.CheckboxInput(attrs={'class': 'form-checkbox'}),
            'notify_admin_new_order': forms.CheckboxInput(attrs={'class': 'form-checkbox'}),
            'notify_vendor_new_order': forms.CheckboxInput(attrs={'class': 'form-checkbox'}),
            'notify_low_stock_alerts': forms.CheckboxInput(attrs={'class': 'form-checkbox'}),
            'seasonal_experience_enabled': forms.CheckboxInput(attrs={'class': 'form-checkbox'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        cal = get_effective_calendar(self.instance)
        for season_key in ('SPRING', 'SUMMER', 'MONSOON', 'AUTUMN', 'WINTER'):
            prefix = season_key.lower()
            self.fields[f'{prefix}_start'].initial = cal[season_key]['start']
            self.fields[f'{prefix}_end'].initial = cal[season_key]['end']

    def clean_default_season(self):
        return self.cleaned_data.get('default_season') or getattr(self.instance, 'default_season', 'WINTER') or 'WINTER'

    def clean_default_animation_effect(self):
        return (
            self.cleaned_data.get('default_animation_effect')
            or getattr(self.instance, 'default_animation_effect', 'SNOWFALL')
            or 'SNOWFALL'
        )

    def clean(self):
        cleaned_data = super().clean()
        cal = get_effective_calendar(self.instance)
        for season_key in ('SPRING', 'SUMMER', 'MONSOON', 'AUTUMN', 'WINTER'):
            prefix = season_key.lower()
            start = (cleaned_data.get(f'{prefix}_start') or '').strip()
            end = (cleaned_data.get(f'{prefix}_end') or '').strip()
            if start and not _is_valid_mmdd(start):
                self.add_error(f'{prefix}_start', _('Use MM-DD format (e.g. 02-01).'))
            if end and not _is_valid_mmdd(end):
                self.add_error(f'{prefix}_end', _('Use MM-DD format (e.g. 03-31).'))
            if start and end and _is_valid_mmdd(start) and _is_valid_mmdd(end):
                cal[season_key] = {'start': start, 'end': end}
        cleaned_data['_parsed_calendar'] = cal
        return cleaned_data

    def save(self, commit=True):
        instance = super().save(commit=False)
        if '_parsed_calendar' in self.cleaned_data:
            instance.seasonal_calendar = self.cleaned_data['_parsed_calendar']
        if commit:
            instance.save()
        return instance

    def clean_store_name(self):
        name = (self.cleaned_data.get('store_name') or '').strip()
        if not name:
            raise forms.ValidationError(_('Store name is required.'))
        return name

    def clean_store_logo(self):
        logo = self.cleaned_data.get('store_logo')
        if not logo or not hasattr(logo, 'size'):
            return logo
        if logo.size > MAX_IMAGE_SIZE_BYTES:
            raise forms.ValidationError(
                _('Store logo must be %(max_mb)s MB or smaller.') % {'max_mb': MAX_IMAGE_SIZE_MB}
            )
        ext = logo.name.rsplit('.', 1)[-1].lower() if '.' in logo.name else ''
        if ext not in ALLOWED_IMAGE_EXTENSIONS:
            raise forms.ValidationError(
                _('Unsupported logo format. Allowed formats: %(exts)s.') % {
                    'exts': ', '.join(sorted(ALLOWED_IMAGE_EXTENSIONS))
                }
            )
        content_type = getattr(logo, 'content_type', '')
        if content_type and not content_type.startswith('image/'):
            raise forms.ValidationError(_('Uploaded logo must be a valid image file.'))
        return logo
