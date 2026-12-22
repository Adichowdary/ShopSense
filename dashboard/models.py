"""
Models for ShopSense Dashboard (Admin Settings).
"""

from decimal import Decimal

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.utils.translation import gettext_lazy as _


class SiteSettings(models.Model):
    """Singleton marketplace settings persisted in the database."""

    class Currency(models.TextChoices):
        INR = 'INR', _('Indian Rupee (INR)')

    # General Settings
    store_name = models.CharField(_('store name'), max_length=120, default='ShopSense')
    store_description = models.TextField(
        _('store description'),
        blank=True,
        default='Multi-vendor e-commerce marketplace and intelligent commerce platform.',
    )
    contact_email = models.EmailField(_('contact email'), blank=True, default='support@shopsense.local')
    contact_phone = models.CharField(_('contact phone'), max_length=25, blank=True, default='')
    store_logo = models.ImageField(_('store logo'), upload_to='site/', blank=True, null=True)

    # Store Settings
    default_currency = models.CharField(
        _('default currency'),
        max_length=10,
        choices=Currency.choices,
        default=Currency.INR,
    )
    tax_rate_percent = models.DecimalField(
        _('tax rate (%)'),
        max_digits=5,
        decimal_places=2,
        default=Decimal('18.00'),
        validators=[MinValueValidator(Decimal('0.00')), MaxValueValidator(Decimal('100.00'))],
    )
    shipping_flat_rate = models.DecimalField(
        _('flat shipping rate (INR)'),
        max_digits=10,
        decimal_places=2,
        default=Decimal('0.00'),
        validators=[MinValueValidator(Decimal('0.00'))],
    )
    free_shipping_threshold = models.DecimalField(
        _('free shipping threshold (INR)'),
        max_digits=10,
        decimal_places=2,
        default=Decimal('999.00'),
        validators=[MinValueValidator(Decimal('0.00'))],
    )
    auto_confirm_orders = models.BooleanField(_('auto-confirm new orders'), default=False)
    allow_order_cancellation = models.BooleanField(_('allow customer order cancellation'), default=True)
    low_stock_threshold = models.PositiveIntegerField(_('default low stock threshold'), default=10)
    allow_backorders = models.BooleanField(_('allow backorders by default'), default=False)

    # Customer Settings
    allow_customer_registration = models.BooleanField(_('allow new customer registration'), default=True)
    require_delivery_address_checkout = models.BooleanField(
        _('require delivery address at checkout'),
        default=True,
    )
    allow_account_deletion_requests = models.BooleanField(
        _('allow customer account deletion requests'),
        default=True,
    )

    # Notification Settings
    enable_email_notifications = models.BooleanField(_('enable email notifications'), default=True)
    notify_admin_new_order = models.BooleanField(_('notify admin on new orders'), default=True)
    notify_vendor_new_order = models.BooleanField(_('notify vendors on new orders'), default=True)
    notify_low_stock_alerts = models.BooleanField(_('notify on low stock alerts'), default=True)

    # Seasonal Experience Configuration
    seasonal_experience_enabled = models.BooleanField(_('enable seasonal experience globally'), default=True)
    default_season = models.CharField(_('default season'), max_length=20, default='WINTER')
    default_animation_effect = models.CharField(_('default animation effect'), max_length=24, default='SNOWFALL')
    seasonal_calendar = models.JSONField(
        _('seasonal calendar configuration'),
        default=dict,
        blank=True,
    )

    # Metadata
    updated_at = models.DateTimeField(_('updated at'), auto_now=True)
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='updated_site_settings',
        verbose_name=_('updated by'),
    )

    class Meta:
        verbose_name = _('site settings')
        verbose_name_plural = _('site settings')

    def __str__(self):
        return f'{self.store_name} Settings'

    def save(self, *args, **kwargs):
        self.pk = 1
        super().save(*args, **kwargs)

    @classmethod
    def get_solo(cls):
        obj, _created = cls.objects.get_or_create(pk=1)
        return obj
