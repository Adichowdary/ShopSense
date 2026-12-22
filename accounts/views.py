"""
Views for ShopSense Accounts app.
"""

import logging

from django.contrib import messages
from django.contrib.auth import login, logout
from django.contrib.auth.mixins import LoginRequiredMixin
from django.contrib.auth.views import (
    LoginView,
    LogoutView,
    PasswordChangeDoneView,
    PasswordChangeView,
    PasswordResetCompleteView,
    PasswordResetConfirmView,
    PasswordResetDoneView,
    PasswordResetView,
)
from django.http import HttpResponseRedirect
from django.shortcuts import redirect, render
from django.urls import reverse_lazy
from django.utils.translation import gettext_lazy as _
from django.views import View
from django.views.generic import CreateView, TemplateView, UpdateView

from .forms import (
    CustomPasswordChangeForm,
    CustomPasswordResetForm,
    CustomSetPasswordForm,
    LoginForm,
    ProfileUpdateForm,
    RegistrationForm,
)
from .models import User

logger = logging.getLogger(__name__)


class CustomLoginView(LoginView):
    """Custom login view with enhanced security."""

    form_class = LoginForm
    template_name = 'accounts/login.html'
    redirect_authenticated_user = True

    def get_success_url(self):
        """Redirect users to their respective portal based on role."""
        redirect_to = self.get_redirect_url()
        user = self.request.user

        # Prevent redirect loops: if next points to a restricted dashboard the user cannot access
        if redirect_to and '/dashboard/' in redirect_to:
            if not (user.is_authenticated and hasattr(user, 'can_access_admin_dashboard') and user.can_access_admin_dashboard()):
                redirect_to = None

        if redirect_to and ('/vendors/' in redirect_to):
            if not (user.is_authenticated and hasattr(user, 'can_access_vendor_dashboard') and user.can_access_vendor_dashboard()):
                redirect_to = None

        if redirect_to:
            return redirect_to

        if user.is_authenticated:
            if hasattr(user, 'can_access_admin_dashboard') and user.can_access_admin_dashboard():
                return reverse_lazy('dashboard:admin_dashboard')
            elif hasattr(user, 'is_vendor') and user.is_vendor():
                return reverse_lazy('vendors:dashboard')
            else:
                return reverse_lazy('store:home')
        return reverse_lazy('store:home')

    def dispatch(self, request, *args, **kwargs):
        if self.redirect_authenticated_user and self.request.user.is_authenticated:
            # Safely redirect authenticated users to their portal to avoid loops
            return HttpResponseRedirect(str(self.get_success_url()))
        return super().dispatch(request, *args, **kwargs)

    def form_valid(self, form):
        """Log the user in and reset failed attempts."""
        user = form.get_user()
        if user.failed_login_attempts or user.locked_until is not None:
            user.reset_failed_login()
        logger.info(f'User {user.email} logged in successfully from IP {self.get_client_ip()}')
        messages.success(self.request, _('Welcome back, %(name)s!') % {'name': user.get_short_name()})
        return super().form_valid(form)

    def form_invalid(self, form):
        """Handle invalid login attempts."""
        email = form.data.get('username', '').lower()
        try:
            user = User.objects.get(email=email)
            user.increment_failed_login()
            logger.warning(f'Failed login attempt for {email} from IP {self.get_client_ip()}')
        except User.DoesNotExist:
            logger.warning(f'Failed login attempt for non-existent email {email} from IP {self.get_client_ip()}')
        return super().form_invalid(form)

    def get_client_ip(self):
        """Get client IP address."""
        x_forwarded_for = self.request.META.get('HTTP_X_FORWARDED_FOR')
        if x_forwarded_for:
            return x_forwarded_for.split(',')[0].strip()
        return self.request.META.get('REMOTE_ADDR', '')

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['page_title'] = _('Sign In')
        return context


class CustomLogoutView(LogoutView):
    """Custom logout view."""

    http_method_names = ['get', 'post', 'options']

    def dispatch(self, request, *args, **kwargs):
        if request.user.is_authenticated:
            logger.info(f'User {request.user.email} logged out')
            messages.info(request, _('You have been logged out successfully.'))
        logout(request)
        return redirect('accounts:login')


class RegistrationView(TemplateView):
    """User registration view."""

    template_name = 'accounts/register.html'

    def _is_registration_enabled(self):
        try:
            from dashboard.models import SiteSettings
            return SiteSettings.get_solo().allow_customer_registration
        except Exception:
            return True

    def get(self, request, *args, **kwargs):
        if request.user.is_authenticated:
            return redirect('dashboard:admin_dashboard')
        if not self._is_registration_enabled():
            messages.error(request, _('Customer registration is currently disabled by the administrator.'))
            return redirect('accounts:login')
        form = RegistrationForm()
        return render(request, self.template_name, {'form': form, 'page_title': _('Create Account')})

    def post(self, request, *args, **kwargs):
        if not self._is_registration_enabled():
            messages.error(request, _('Customer registration is currently disabled by the administrator.'))
            return redirect('accounts:login')
        form = RegistrationForm(request.POST)
        if form.is_valid():
            user = form.save()
            logger.info(f'New user registered: {user.email} with role {user.role}')
            messages.success(
                request,
                _('Your account has been created successfully! Please sign in.')
            )
            return redirect('accounts:login')
        return render(request, self.template_name, {'form': form, 'page_title': _('Create Account')})


class CustomPasswordResetView(PasswordResetView):
    """Custom password reset view."""

    form_class = CustomPasswordResetForm
    template_name = 'registration/password_reset_form.html'
    email_template_name = 'registration/password_reset_email.html'
    subject_template_name = 'registration/password_reset_subject.txt'
    success_url = reverse_lazy('accounts:password_reset_done')

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['page_title'] = _('Reset Password')
        return context


class CustomPasswordResetDoneView(PasswordResetDoneView):
    """Password reset done view."""

    template_name = 'registration/password_reset_done.html'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['page_title'] = _('Check Your Email')
        return context


class CustomPasswordResetConfirmView(PasswordResetConfirmView):
    """Password reset confirm view."""

    form_class = CustomSetPasswordForm
    template_name = 'registration/password_reset_confirm.html'
    success_url = reverse_lazy('accounts:password_reset_complete')

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['page_title'] = _('Set New Password')
        return context


class CustomPasswordResetCompleteView(PasswordResetCompleteView):
    """Password reset complete view."""

    template_name = 'registration/password_reset_complete.html'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['page_title'] = _('Password Reset Complete')
        return context


class CustomPasswordChangeView(LoginRequiredMixin, PasswordChangeView):
    """Custom password change view."""

    form_class = CustomPasswordChangeForm
    template_name = 'accounts/password_change.html'
    success_url = reverse_lazy('accounts:password_change_done')

    def get_template_names(self):
        if hasattr(self.request.user, 'role') and self.request.user.role == 'ADMIN':
            return ['accounts/password_change_admin.html']
        return ['accounts/password_change.html']

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['page_title'] = _('Change Password')
        return context

    def form_valid(self, form):
        messages.success(self.request, _('Your password has been changed successfully.'))
        return super().form_valid(form)


class CustomPasswordChangeDoneView(LoginRequiredMixin, PasswordChangeDoneView):
    """Password change done view."""

    template_name = 'accounts/password_change_done.html'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['page_title'] = _('Password Changed')
        return context


class ProfileView(LoginRequiredMixin, TemplateView):
    """User profile and customer account dashboard view."""

    template_name = 'accounts/profile.html'

    def get_template_names(self):
        if hasattr(self.request.user, 'role') and self.request.user.role == 'ADMIN':
            return ['accounts/profile_admin.html']
        return ['accounts/profile.html']

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['page_title'] = _('My Profile')
        context['user'] = self.request.user
        
        # Populate customer account details safely
        user = self.request.user
        if hasattr(user, 'orders'):
            context['recent_orders'] = user.orders.all().order_by('-created_at')[:5]
            context['total_orders_count'] = user.orders.count()
        else:
            context['recent_orders'] = []
            context['total_orders_count'] = 0

        if hasattr(user, 'addresses'):
            context['saved_addresses'] = user.addresses.all()
        else:
            context['saved_addresses'] = []

        if hasattr(user, 'cart'):
            context['cart_items_count'] = user.cart.total_items
        else:
            context['cart_items_count'] = 0

        return context


class ProfileUpdateView(LoginRequiredMixin, UpdateView):
    """Update user profile."""

    form_class = ProfileUpdateForm
    template_name = 'accounts/profile_edit.html'
    success_url = reverse_lazy('accounts:profile')

    def get_template_names(self):
        if hasattr(self.request.user, 'role') and self.request.user.role == 'ADMIN':
            return ['accounts/profile_edit_admin.html']
        return ['accounts/profile_edit.html']

    def get_object(self):
        return self.request.user

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['page_title'] = _('Edit Profile')
        return context

    def form_valid(self, form):
        messages.success(self.request, _('Your profile has been updated successfully.'))
        return super().form_valid(form)


class CustomerSettingsView(LoginRequiredMixin, TemplateView):
    """Unified customer account settings view (Profile, Security, Addresses, Notifications, Privacy)."""

    template_name = 'accounts/settings.html'

    def _allow_deletion_requests(self):
        try:
            from dashboard.models import SiteSettings
            return SiteSettings.get_solo().allow_account_deletion_requests
        except Exception:
            return True

    def _build_context(
        self,
        profile_form=None,
        password_form=None,
        notification_form=None,
        privacy_form=None,
        appearance_form=None,
        deletion_form=None,
        active_section='profile',
    ):
        from .forms import (
            AccountDeletionRequestForm,
            CustomerAppearanceSettingsForm,
            CustomerNotificationSettingsForm,
            CustomerPrivacySettingsForm,
            CustomerProfileSettingsForm,
        )
        from .models import CustomerAccountSettings
        from .seasonal_service import SEASONS_CATALOG, resolve_customer_seasonal_experience
        from orders.models import Address

        user = self.request.user
        account_settings = CustomerAccountSettings.get_for_user(user)
        return {
            'page_title': _('Account Settings'),
            'active_section': active_section,
            'account_settings': account_settings,
            'seasons_catalog': SEASONS_CATALOG,
            'resolved_seasonal': resolve_customer_seasonal_experience(user),
            'profile_form': profile_form or CustomerProfileSettingsForm(instance=user),
            'password_form': password_form or CustomPasswordChangeForm(user=user),
            'notification_form': notification_form or CustomerNotificationSettingsForm(instance=account_settings),
            'privacy_form': privacy_form or CustomerPrivacySettingsForm(instance=account_settings),
            'appearance_form': appearance_form or CustomerAppearanceSettingsForm(instance=account_settings),
            'deletion_form': deletion_form or AccountDeletionRequestForm(user=user),
            'saved_addresses': Address.objects.filter(user=user).order_by('-is_default', '-created_at'),
            'allow_deletion_requests': self._allow_deletion_requests(),
        }

    def get(self, request, *args, **kwargs):
        section = request.GET.get('section', 'profile')
        return self.render_to_response(self._build_context(active_section=section))

    def post(self, request, *args, **kwargs):
        from django.contrib.auth import update_session_auth_hash
        from django.utils import timezone
        from .forms import (
            AccountDeletionRequestForm,
            CustomerNotificationSettingsForm,
            CustomerPrivacySettingsForm,
            CustomerProfileSettingsForm,
        )
        from .models import CustomerAccountSettings

        user = request.user
        account_settings = CustomerAccountSettings.get_for_user(user)
        action = (request.POST.get('action') or 'profile').strip()

        if action == 'profile':
            form = CustomerProfileSettingsForm(request.POST, instance=user)
            if form.is_valid():
                form.save()
                messages.success(request, _('Profile details updated successfully.'))
                return redirect('accounts:customer_settings')
            messages.error(request, _('Please correct the errors in your profile details.'))
            return self.render_to_response(self._build_context(profile_form=form, active_section='profile'))

        if action == 'password':
            form = CustomPasswordChangeForm(user=user, data=request.POST)
            if form.is_valid():
                updated_user = form.save()
                update_session_auth_hash(request, updated_user)
                messages.success(request, _('Your password has been changed successfully.'))
                return redirect(f"{reverse_lazy('accounts:customer_settings')}?section=security")
            messages.error(request, _('Please fix the password errors below.'))
            return self.render_to_response(self._build_context(password_form=form, active_section='security'))

        if action == 'notifications':
            form = CustomerNotificationSettingsForm(request.POST, instance=account_settings)
            if form.is_valid():
                form.save()
                messages.success(request, _('Notification preferences saved.'))
                return redirect(f"{reverse_lazy('accounts:customer_settings')}?section=notifications")
            messages.error(request, _('Could not save notification preferences.'))
            return self.render_to_response(self._build_context(notification_form=form, active_section='notifications'))

        if action == 'privacy':
            form = CustomerPrivacySettingsForm(request.POST, instance=account_settings)
            if form.is_valid():
                form.save()
                messages.success(request, _('Privacy preferences saved.'))
                return redirect(f"{reverse_lazy('accounts:customer_settings')}?section=privacy")
            messages.error(request, _('Could not save privacy preferences.'))
            return self.render_to_response(self._build_context(privacy_form=form, active_section='privacy'))

        if action == 'appearance':
            from .forms import CustomerAppearanceSettingsForm
            form = CustomerAppearanceSettingsForm(request.POST, instance=account_settings)
            if form.is_valid():
                form.save()
                messages.success(request, _('Appearance & seasonal experience preferences saved.'))
                return redirect(f"{reverse_lazy('accounts:customer_settings')}?section=appearance")
            messages.error(request, _('Please correct the seasonal appearance errors below.'))
            return self.render_to_response(self._build_context(appearance_form=form, active_section='appearance'))

        if action == 'appearance_reset':
            account_settings.selection_mode = CustomerAccountSettings.SelectionMode.AUTO
            account_settings.animation_enabled = True
            account_settings.preferred_season = CustomerAccountSettings.Season.WINTER
            account_settings.preferred_effect = CustomerAccountSettings.AnimationEffect.SNOWFALL
            account_settings.animation_intensity = CustomerAccountSettings.AnimationIntensity.MEDIUM
            account_settings.timezone = 'Asia/Kolkata'
            account_settings.save(
                update_fields=[
                    'selection_mode',
                    'animation_enabled',
                    'preferred_season',
                    'preferred_effect',
                    'animation_intensity',
                    'timezone',
                    'updated_at',
                ]
            )
            messages.success(request, _('Seasonal appearance preferences reset to default (Automatic IST Calendar).'))
            return redirect(f"{reverse_lazy('accounts:customer_settings')}?section=appearance")

        if action == 'deletion_request':
            if not self._allow_deletion_requests():
                messages.error(request, _('Account deletion requests are currently disabled.'))
                return redirect(f"{reverse_lazy('accounts:customer_settings')}?section=privacy")
            form = AccountDeletionRequestForm(user=user, data=request.POST)
            if form.is_valid():
                account_settings.deletion_requested = True
                account_settings.deletion_requested_at = timezone.now()
                account_settings.deletion_reason = (form.cleaned_data.get('deletion_reason') or '').strip()
                account_settings.save(
                    update_fields=['deletion_requested', 'deletion_requested_at', 'deletion_reason', 'updated_at']
                )
                messages.success(
                    request,
                    _('Your account deletion request has been submitted. Order and payment records are preserved for compliance.'),
                )
                return redirect(f"{reverse_lazy('accounts:customer_settings')}?section=privacy")
            messages.error(request, _('Please confirm your password and checkbox before submitting a deletion request.'))
            return self.render_to_response(self._build_context(deletion_form=form, active_section='privacy'))

        messages.error(request, _('Invalid settings action.'))
        return redirect('accounts:customer_settings')


class CustomerAddressCreateView(LoginRequiredMixin, CreateView):
    """Create a saved delivery address for the authenticated user."""

    template_name = 'accounts/address_form.html'

    def get_form_class(self):
        from .forms import CustomerAddressForm
        return CustomerAddressForm

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['page_title'] = _('Add Delivery Address')
        context['is_edit'] = False
        return context

    def form_valid(self, form):
        address = form.save(commit=False)
        address.user = self.request.user
        address.save()
        messages.success(self.request, _('Delivery address added successfully.'))
        return redirect(f"{reverse_lazy('accounts:customer_settings')}?section=addresses")


class CustomerAddressUpdateView(LoginRequiredMixin, UpdateView):
    """Edit an existing delivery address owned by the authenticated user."""

    template_name = 'accounts/address_form.html'

    def get_form_class(self):
        from .forms import CustomerAddressForm
        return CustomerAddressForm

    def get_queryset(self):
        from orders.models import Address
        return Address.objects.filter(user=self.request.user)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['page_title'] = _('Edit Delivery Address')
        context['is_edit'] = True
        return context

    def form_valid(self, form):
        form.save()
        messages.success(self.request, _('Delivery address updated successfully.'))
        return redirect(f"{reverse_lazy('accounts:customer_settings')}?section=addresses")


class CustomerAddressDeleteView(LoginRequiredMixin, View):
    """Safely delete a saved delivery address owned by the authenticated user."""

    def post(self, request, pk):
        from django.shortcuts import get_object_or_404
        from orders.models import Address

        address = get_object_or_404(Address, pk=pk, user=request.user)
        address.delete()
        messages.success(request, _('Delivery address removed.'))
        return redirect(f"{reverse_lazy('accounts:customer_settings')}?section=addresses")


class CustomerAddressDefaultView(LoginRequiredMixin, View):
    """Set a saved delivery address as default for the authenticated user."""

    def post(self, request, pk):
        from django.shortcuts import get_object_or_404
        from orders.models import Address

        address = get_object_or_404(Address, pk=pk, user=request.user)
        address.is_default = True
        address.save()
        messages.success(request, _('Default delivery address updated.'))
        return redirect(f"{reverse_lazy('accounts:customer_settings')}?section=addresses")


class CustomerSeasonalPreferenceAPIView(LoginRequiredMixin, View):
    """CSRF-protected endpoint for authenticated users to update homepage seasonal preferences."""

    SEASON_DEFAULT_EFFECTS = {
        'SPRING': 'PETALS',
        'SUMMER': 'SUNLIGHT',
        'MONSOON': 'RAINDROPS',
        'AUTUMN': 'LEAVES',
        'WINTER': 'SNOWFALL',
        'FESTIVE': 'FESTIVE_LIGHTS',
    }

    def post(self, request):
        import json
        from django.http import JsonResponse
        from .models import CustomerAccountSettings

        try:
            payload = json.loads(request.body.decode('utf-8')) if request.body else request.POST
        except (ValueError, UnicodeDecodeError):
            return JsonResponse({'error': 'Invalid JSON payload.'}, status=400)

        prefs = CustomerAccountSettings.get_for_user(request.user)
        updated_fields = ['updated_at']

        mode = payload.get('selection_mode')
        if mode is not None:
            valid_modes = {c[0] for c in CustomerAccountSettings.SelectionMode.choices}
            if mode not in valid_modes:
                return JsonResponse({'error': 'Invalid selection mode.'}, status=400)
            prefs.selection_mode = mode
            updated_fields.append('selection_mode')

        tz = payload.get('timezone')
        if tz is not None:
            prefs.timezone = str(tz)[:64]
            updated_fields.append('timezone')

        season = payload.get('preferred_season')
        if season is not None:
            valid_seasons = {c[0] for c in CustomerAccountSettings.Season.choices}
            if season not in valid_seasons:
                return JsonResponse({'error': 'Invalid season.'}, status=400)
            prefs.preferred_season = season
            updated_fields.append('preferred_season')
            if 'preferred_effect' not in payload:
                prefs.preferred_effect = self.SEASON_DEFAULT_EFFECTS[season]
                updated_fields.append('preferred_effect')

        effect = payload.get('preferred_effect')
        if effect is not None:
            valid_effects = {c[0] for c in CustomerAccountSettings.AnimationEffect.choices}
            if effect not in valid_effects:
                return JsonResponse({'error': 'Invalid animation effect.'}, status=400)
            prefs.preferred_effect = effect
            if 'preferred_effect' not in updated_fields:
                updated_fields.append('preferred_effect')

        intensity = payload.get('animation_intensity')
        if intensity is not None:
            valid_intensities = {c[0] for c in CustomerAccountSettings.AnimationIntensity.choices}
            if intensity not in valid_intensities:
                return JsonResponse({'error': 'Invalid animation intensity.'}, status=400)
            prefs.animation_intensity = intensity
            updated_fields.append('animation_intensity')

        if 'animation_enabled' in payload:
            raw_enabled = payload.get('animation_enabled')
            if isinstance(raw_enabled, bool):
                prefs.animation_enabled = raw_enabled
            elif isinstance(raw_enabled, str):
                prefs.animation_enabled = raw_enabled.lower() in ('true', '1', 'on', 'yes')
            else:
                return JsonResponse({'error': 'Invalid animation_enabled value.'}, status=400)
            updated_fields.append('animation_enabled')

        prefs.save(update_fields=updated_fields)
        return JsonResponse({
            'selection_mode': prefs.selection_mode,
            'preferred_season': prefs.preferred_season,
            'preferred_effect': prefs.preferred_effect,
            'animation_enabled': prefs.animation_enabled,
            'animation_intensity': prefs.animation_intensity,
            'timezone': prefs.timezone,
        })