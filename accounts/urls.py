"""
URL configuration for ShopSense Accounts app.
"""

from django.urls import path

from . import views

app_name = 'accounts'

urlpatterns = [
    path('login/', views.CustomLoginView.as_view(), name='login'),
    path('logout/', views.CustomLogoutView.as_view(), name='logout'),
    path('register/', views.RegistrationView.as_view(), name='register'),
    path('profile/', views.ProfileView.as_view(), name='profile'),
    path('profile/edit/', views.ProfileUpdateView.as_view(), name='profile_edit'),
    path('settings/', views.CustomerSettingsView.as_view(), name='customer_settings'),
    path('settings/seasonal/', views.CustomerSeasonalPreferenceAPIView.as_view(), name='seasonal_preference_update'),
    path('settings/addresses/create/', views.CustomerAddressCreateView.as_view(), name='address_create'),
    path('settings/addresses/<int:pk>/edit/', views.CustomerAddressUpdateView.as_view(), name='address_edit'),
    path('settings/addresses/<int:pk>/delete/', views.CustomerAddressDeleteView.as_view(), name='address_delete'),
    path('settings/addresses/<int:pk>/default/', views.CustomerAddressDefaultView.as_view(), name='address_set_default'),
    path('password/change/', views.CustomPasswordChangeView.as_view(), name='password_change'),
    path('password/change/done/', views.CustomPasswordChangeDoneView.as_view(), name='password_change_done'),
    path('password/reset/', views.CustomPasswordResetView.as_view(), name='password_reset'),
    path('password/reset/done/', views.CustomPasswordResetDoneView.as_view(), name='password_reset_done'),
    path('password/reset/<uidb64>/<token>/', views.CustomPasswordResetConfirmView.as_view(), name='password_reset_confirm'),
    path('password/reset/complete/', views.CustomPasswordResetCompleteView.as_view(), name='password_reset_complete'),
]