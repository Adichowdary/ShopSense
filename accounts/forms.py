"""
Forms for ShopSense Accounts app.
"""

from django import forms
from django.contrib.auth import authenticate
from django.contrib.auth.forms import (
    AuthenticationForm,
    PasswordChangeForm,
    PasswordResetForm,
    SetPasswordForm,
    UserCreationForm,
)
from django.core.exceptions import ValidationError
from django.utils.translation import gettext_lazy as _

from .models import User


class LoginForm(AuthenticationForm):
    """Custom login form with email instead of username."""

    username = forms.EmailField(
        label=_('Email Address'),
        widget=forms.EmailInput(attrs={
            'class': 'form-input',
            'placeholder': 'Enter your email address',
            'autocomplete': 'email',
            'autofocus': True,
        })
    )
    password = forms.CharField(
        label=_('Password'),
        strip=False,
        widget=forms.PasswordInput(attrs={
            'class': 'form-input',
            'placeholder': 'Enter your password',
            'autocomplete': 'current-password',
        }),
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['username'].widget.attrs['aria-label'] = 'Email Address'
        self.fields['password'].widget.attrs['aria-label'] = 'Password'

    def clean(self):
        """Authenticate user with email and password."""
        username = self.cleaned_data.get('username')
        password = self.cleaned_data.get('password')

        if username and password:
            self.user_cache = authenticate(
                self.request,
                username=username,
                password=password,
            )
            if self.user_cache is None:
                raise ValidationError(
                    _('Invalid email or password.'),
                    code='invalid_login',
                )
            self.confirm_login_allowed(self.user_cache)
        return self.cleaned_data

    def confirm_login_allowed(self, user):
        """Check if user is allowed to log in."""
        if user.is_locked():
            raise ValidationError(
                _('This account is temporarily locked due to too many failed login attempts. '
                  'Please try again in 15 minutes.'),
                code='account_locked',
            )


class RegistrationForm(UserCreationForm):
    """Custom registration form."""

    email = forms.EmailField(
        label=_('Email Address'),
        required=True,
        widget=forms.EmailInput(attrs={
            'class': 'form-input',
            'placeholder': 'Enter your email address',
            'autocomplete': 'email',
        })
    )
    first_name = forms.CharField(
        label=_('First Name'),
        max_length=150,
        required=True,
        widget=forms.TextInput(attrs={
            'class': 'form-input',
            'placeholder': 'Enter your first name',
            'autocomplete': 'given-name',
        })
    )
    last_name = forms.CharField(
        label=_('Last Name'),
        max_length=150,
        required=True,
        widget=forms.TextInput(attrs={
            'class': 'form-input',
            'placeholder': 'Enter your last name',
            'autocomplete': 'family-name',
        })
    )
    phone = forms.CharField(
        label=_('Phone Number'),
        max_length=20,
        required=False,
        widget=forms.TextInput(attrs={
            'class': 'form-input',
            'placeholder': 'Enter your phone number (optional)',
            'autocomplete': 'tel',
        })
    )
    role = forms.ChoiceField(
        label=_('Register As'),
        choices=User.Role.choices,
        initial=User.Role.CUSTOMER,
        widget=forms.Select(attrs={
            'class': 'form-select',
        })
    )
    password1 = forms.CharField(
        label=_('Password'),
        strip=False,
        widget=forms.PasswordInput(attrs={
            'class': 'form-input',
            'placeholder': 'Create a password',
            'autocomplete': 'new-password',
        }),
        help_text=_('Must be at least 10 characters with uppercase, lowercase, digit, and special character.')
    )
    password2 = forms.CharField(
        label=_('Confirm Password'),
        strip=False,
        widget=forms.PasswordInput(attrs={
            'class': 'form-input',
            'placeholder': 'Confirm your password',
            'autocomplete': 'new-password',
        }),
    )

    class Meta:
        model = User
        fields = ('email', 'first_name', 'last_name', 'phone', 'role', 'password1', 'password2')

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Restrict role choices for public registration
        self.fields['role'].choices = [
            (User.Role.CUSTOMER, _('Customer')),
            (User.Role.VENDOR, _('Vendor')),
        ]

    def clean_email(self):
        email = self.cleaned_data['email'].lower()
        if User.objects.filter(email=email).exists():
            raise ValidationError(_('An account with this email already exists.'))
        return email

    def save(self, commit=True):
        user = super().save(commit=False)
        user.email = self.cleaned_data['email'].lower()
        user.first_name = self.cleaned_data['first_name']
        user.last_name = self.cleaned_data['last_name']
        user.phone = self.cleaned_data['phone']
        user.role = self.cleaned_data['role']
        if commit:
            user.save()
        return user


class CustomPasswordResetForm(PasswordResetForm):
    """Custom password reset form."""

    email = forms.EmailField(
        label=_('Email Address'),
        widget=forms.EmailInput(attrs={
            'class': 'form-input',
            'placeholder': 'Enter your registered email address',
            'autocomplete': 'email',
        })
    )

    def get_users(self, email):
        """Return users matching the email."""
        return User.objects.filter(email__iexact=email, is_active=True)


class CustomSetPasswordForm(SetPasswordForm):
    """Custom set password form."""

    new_password1 = forms.CharField(
        label=_('New Password'),
        strip=False,
        widget=forms.PasswordInput(attrs={
            'class': 'form-input',
            'placeholder': 'Enter new password',
            'autocomplete': 'new-password',
        }),
    )
    new_password2 = forms.CharField(
        label=_('Confirm New Password'),
        strip=False,
        widget=forms.PasswordInput(attrs={
            'class': 'form-input',
            'placeholder': 'Confirm new password',
            'autocomplete': 'new-password',
        }),
    )


class CustomPasswordChangeForm(PasswordChangeForm):
    """Custom password change form."""

    old_password = forms.CharField(
        label=_('Current Password'),
        strip=False,
        widget=forms.PasswordInput(attrs={
            'class': 'form-input',
            'placeholder': 'Enter current password',
            'autocomplete': 'current-password',
        }),
    )
    new_password1 = forms.CharField(
        label=_('New Password'),
        strip=False,
        widget=forms.PasswordInput(attrs={
            'class': 'form-input',
            'placeholder': 'Enter new password',
            'autocomplete': 'new-password',
        }),
    )
    new_password2 = forms.CharField(
        label=_('Confirm New Password'),
        strip=False,
        widget=forms.PasswordInput(attrs={
            'class': 'form-input',
            'placeholder': 'Confirm new password',
            'autocomplete': 'new-password',
        }),
    )


class ProfileUpdateForm(forms.ModelForm):
    """Form for updating user profile."""

    class Meta:
        model = User
        fields = ['first_name', 'last_name', 'phone']
        widgets = {
            'first_name': forms.TextInput(attrs={
                'class': 'form-input',
                'placeholder': 'First name',
            }),
            'last_name': forms.TextInput(attrs={
                'class': 'form-input',
                'placeholder': 'Last name',
            }),
            'phone': forms.TextInput(attrs={
                'class': 'form-input',
                'placeholder': 'Phone number',
            }),
        }


class CustomerProfileSettingsForm(forms.ModelForm):
    """Customer profile settings form supporting verified email and phone updates."""

    class Meta:
        model = User
        fields = ['first_name', 'last_name', 'email', 'phone']
        widgets = {
            'first_name': forms.TextInput(attrs={'class': 'form-input', 'placeholder': _('First name')}),
            'last_name': forms.TextInput(attrs={'class': 'form-input', 'placeholder': _('Last name')}),
            'email': forms.EmailInput(attrs={'class': 'form-input', 'placeholder': _('Email address')}),
            'phone': forms.TextInput(attrs={'class': 'form-input', 'placeholder': _('Phone number')}),
        }

    def clean_email(self):
        email = (self.cleaned_data.get('email') or '').strip().lower()
        if not email:
            raise forms.ValidationError(_('Email address is required.'))
        qs = User.objects.filter(email__iexact=email)
        if self.instance and self.instance.pk:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise forms.ValidationError(_('This email address is already registered to another account.'))
        return email


class CustomerNotificationSettingsForm(forms.ModelForm):
    """Form for customer email and order notification preferences."""

    class Meta:
        from .models import CustomerAccountSettings

        model = CustomerAccountSettings
        fields = ['notify_order_updates', 'notify_promotions', 'notify_security_alerts']
        widgets = {
            'notify_order_updates': forms.CheckboxInput(attrs={'class': 'form-checkbox'}),
            'notify_promotions': forms.CheckboxInput(attrs={'class': 'form-checkbox'}),
            'notify_security_alerts': forms.CheckboxInput(attrs={'class': 'form-checkbox'}),
        }


class CustomerPrivacySettingsForm(forms.ModelForm):
    """Form for customer privacy and personalization preferences."""

    class Meta:
        from .models import CustomerAccountSettings

        model = CustomerAccountSettings
        fields = ['share_recommendations_activity', 'marketing_consent']
        widgets = {
            'share_recommendations_activity': forms.CheckboxInput(attrs={'class': 'form-checkbox'}),
            'marketing_consent': forms.CheckboxInput(attrs={'class': 'form-checkbox'}),
        }


class CustomerAppearanceSettingsForm(forms.ModelForm):
    """Form for customer 3D seasonal homepage experience and animation preferences."""

    TIMEZONE_CHOICES = [
        ('Asia/Kolkata', 'Asia/Kolkata (IST - India)'),
        ('UTC', 'UTC'),
        ('Asia/Dubai', 'Asia/Dubai (GST)'),
        ('Europe/London', 'Europe/London'),
        ('America/New_York', 'America/New_York'),
    ]

    timezone = forms.ChoiceField(
        label=_('Timezone (Automatic Season Calendar)'),
        choices=TIMEZONE_CHOICES,
        widget=forms.Select(attrs={'class': 'form-select'}),
    )

    class Meta:
        from .models import CustomerAccountSettings

        model = CustomerAccountSettings
        fields = [
            'selection_mode',
            'animation_enabled',
            'preferred_season',
            'preferred_effect',
            'animation_intensity',
            'timezone',
        ]
        widgets = {
            'selection_mode': forms.Select(attrs={'class': 'form-select'}),
            'animation_enabled': forms.CheckboxInput(attrs={'class': 'form-checkbox'}),
            'preferred_season': forms.Select(attrs={'class': 'form-select'}),
            'preferred_effect': forms.Select(attrs={'class': 'form-select'}),
            'animation_intensity': forms.Select(attrs={'class': 'form-select'}),
        }


class AccountDeletionRequestForm(forms.Form):
    """Confirmation form for submitting an account deletion request without purging order history."""

    current_password = forms.CharField(
        label=_('Current Password'),
        strip=False,
        widget=forms.PasswordInput(attrs={'class': 'form-input', 'autocomplete': 'current-password'}),
    )
    deletion_reason = forms.CharField(
        label=_('Reason (optional)'),
        required=False,
        widget=forms.Textarea(attrs={'class': 'form-textarea', 'rows': 2, 'placeholder': _('Optional reason for leaving...')}),
    )
    confirm_deletion = forms.BooleanField(
        label=_('I understand that my account deletion request will be reviewed and historical order/payment records will be retained for compliance.'),
        required=True,
        widget=forms.CheckboxInput(attrs={'class': 'form-checkbox'}),
    )

    def __init__(self, user, *args, **kwargs):
        self.user = user
        super().__init__(*args, **kwargs)

    def clean_current_password(self):
        password = self.cleaned_data.get('current_password') or ''
        if not self.user.check_password(password):
            raise forms.ValidationError(_('Your current password was entered incorrectly.'))
        return password


class CustomerAddressForm(forms.ModelForm):
    """Saved delivery address form preserving ShopSense checkout address validation."""

    class Meta:
        from orders.models import Address

        model = Address
        fields = [
            'first_name',
            'last_name',
            'phone',
            'street_address',
            'city',
            'state',
            'postal_code',
            'country',
            'is_default',
        ]
        widgets = {
            'first_name': forms.TextInput(attrs={'class': 'form-input'}),
            'last_name': forms.TextInput(attrs={'class': 'form-input'}),
            'phone': forms.TextInput(attrs={'class': 'form-input'}),
            'street_address': forms.Textarea(attrs={'class': 'form-textarea', 'rows': 2}),
            'city': forms.TextInput(attrs={'class': 'form-input'}),
            'state': forms.TextInput(attrs={'class': 'form-input'}),
            'postal_code': forms.TextInput(attrs={'class': 'form-input'}),
            'country': forms.TextInput(attrs={'class': 'form-input'}),
            'is_default': forms.CheckboxInput(attrs={'class': 'form-checkbox'}),
        }

    def clean(self):
        cleaned_data = super().clean()
        from orders.views import validate_shipping_address_data

        errors = validate_shipping_address_data(
            first_name=(cleaned_data.get('first_name') or '').strip(),
            last_name=(cleaned_data.get('last_name') or '').strip(),
            phone=(cleaned_data.get('phone') or '').strip(),
            street_address=(cleaned_data.get('street_address') or '').strip(),
            city=(cleaned_data.get('city') or '').strip(),
            state=(cleaned_data.get('state') or '').strip(),
            postal_code=(cleaned_data.get('postal_code') or '').strip(),
            country=(cleaned_data.get('country') or '').strip(),
        )
        for msg in errors:
            self.add_error(None, msg)
        return cleaned_data