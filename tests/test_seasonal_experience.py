"""
Automated tests for ShopSense Settings-Based Automatic & Manual Seasonal Experience.
Uses mocked dates and Asia/Kolkata timezone checks.
"""

from datetime import datetime, timezone as dt_timezone
import json
from unittest.mock import patch

import pytest
from django.urls import reverse

from accounts.models import CustomerAccountSettings, User
from accounts.seasonal_service import detect_season_for_date, resolve_customer_seasonal_experience
from dashboard.models import SiteSettings


@pytest.fixture
def cust_a(db):
    return User.objects.create_user(
        email='seasonal_a@shopsense.test',
        password='StrongPass!123',
        first_name='Season',
        last_name='Alpha',
        role=User.Role.CUSTOMER,
    )


@pytest.fixture
def cust_b(db):
    return User.objects.create_user(
        email='seasonal_b@shopsense.test',
        password='StrongPass!123',
        first_name='Season',
        last_name='Beta',
        role=User.Role.CUSTOMER,
    )


@pytest.fixture
def admin_user(db):
    return User.objects.create_user(
        email='seasonal_admin@shopsense.test',
        password='StrongPass!123',
        first_name='Admin',
        last_name='User',
        role=User.Role.ADMIN,
        is_staff=True,
    )


@pytest.mark.django_db
class TestSeasonalExperience:
    @pytest.mark.parametrize(
        'mock_utc_dt,expected_season',
        [
            (datetime(2026, 2, 1, 6, 0, tzinfo=dt_timezone.utc), 'SPRING'),
            (datetime(2026, 3, 31, 6, 0, tzinfo=dt_timezone.utc), 'SPRING'),
            (datetime(2026, 4, 1, 6, 0, tzinfo=dt_timezone.utc), 'SUMMER'),
            (datetime(2026, 6, 30, 6, 0, tzinfo=dt_timezone.utc), 'SUMMER'),
            (datetime(2026, 7, 1, 6, 0, tzinfo=dt_timezone.utc), 'MONSOON'),
            (datetime(2026, 9, 30, 6, 0, tzinfo=dt_timezone.utc), 'MONSOON'),
            (datetime(2026, 10, 1, 6, 0, tzinfo=dt_timezone.utc), 'AUTUMN'),
            (datetime(2026, 11, 30, 6, 0, tzinfo=dt_timezone.utc), 'AUTUMN'),
            (datetime(2026, 12, 1, 6, 0, tzinfo=dt_timezone.utc), 'WINTER'),
            (datetime(2026, 12, 31, 6, 0, tzinfo=dt_timezone.utc), 'WINTER'),
            (datetime(2027, 1, 1, 6, 0, tzinfo=dt_timezone.utc), 'WINTER'),
            (datetime(2027, 1, 31, 6, 0, tzinfo=dt_timezone.utc), 'WINTER'),
        ],
    )
    def test_automatic_indian_calendar_and_dec_jan_wraparound(self, cust_a, mock_utc_dt, expected_season):
        prefs = CustomerAccountSettings.get_for_user(cust_a)
        assert prefs.selection_mode == 'AUTO'
        assert prefs.timezone == 'Asia/Kolkata'

        with patch('accounts.seasonal_service._now', return_value=mock_utc_dt):
            resolved = resolve_customer_seasonal_experience(cust_a)
            assert resolved['selection_mode'] == 'AUTO'
            assert resolved['active_season'] == expected_season

    def test_timezone_boundary_ist_vs_utc(self, cust_a):
        # 2026-03-31 18:45 UTC == 2026-04-01 00:15 IST (Spring in UTC, Summer in Asia/Kolkata)
        boundary_dt = datetime(2026, 3, 31, 18, 45, tzinfo=dt_timezone.utc)
        assert detect_season_for_date(boundary_dt, tz_name='UTC') == 'SPRING'
        assert detect_season_for_date(boundary_dt, tz_name='Asia/Kolkata') == 'SUMMER'

    def test_homepage_has_no_permanent_left_dock_and_persists_manual_vs_auto(self, client, cust_a):
        assert client.login(username=cust_a.email, password='StrongPass!123')

        # Homepage has no permanent left-side season dock
        with patch('accounts.seasonal_service._now', return_value=datetime(2026, 8, 15, 6, 0, tzinfo=dt_timezone.utc)):
            home_auto = client.get(reverse('store:home')).content.decode('utf-8')
            assert 'seasonal-nav-dock' not in home_auto
            assert 'data-mode="AUTO"' in home_auto
            assert 'data-season="MONSOON"' in home_auto
            assert reverse('accounts:customer_settings') in home_auto

        # Switch AUTO -> MANUAL (Festive) via Settings
        resp = client.post(
            reverse('accounts:customer_settings'),
            {
                'action': 'appearance',
                'selection_mode': 'MANUAL',
                'animation_enabled': 'on',
                'preferred_season': 'FESTIVE',
                'preferred_effect': 'FESTIVE_LIGHTS',
                'animation_intensity': 'HIGH',
                'timezone': 'Asia/Kolkata',
            },
        )
        assert resp.status_code == 302
        assert resp.url.startswith(reverse('accounts:customer_settings'))
        assert CustomerAccountSettings.get_for_user(cust_a).selection_mode == 'MANUAL'

        # Logout and re-login under a Summer date -> MANUAL Festive must NOT be overwritten
        client.logout()
        assert client.login(username=cust_a.email, password='StrongPass!123')
        with patch('accounts.seasonal_service._now', return_value=datetime(2026, 5, 10, 6, 0, tzinfo=dt_timezone.utc)):
            home_manual = client.get(reverse('store:home')).content.decode('utf-8')
            assert 'data-mode="MANUAL"' in home_manual
            assert 'data-season="FESTIVE"' in home_manual
            assert 'data-effect="FESTIVE_LIGHTS"' in home_manual

        # Turn animations OFF while staying MANUAL
        client.post(
            reverse('accounts:customer_settings'),
            {
                'action': 'appearance',
                'selection_mode': 'MANUAL',
                'preferred_season': 'FESTIVE',
                'preferred_effect': 'FESTIVE_LIGHTS',
                'animation_intensity': 'LOW',
                'timezone': 'Asia/Kolkata',
            },
        )
        home_off = client.get(reverse('store:home')).content.decode('utf-8')
        assert 'data-enabled="false"' in home_off
        assert 'data-season="FESTIVE"' in home_off

        # Switch MANUAL -> AUTO via Reset to Default
        client.post(reverse('accounts:customer_settings'), {'action': 'appearance_reset'})
        with patch('accounts.seasonal_service._now', return_value=datetime(2026, 5, 10, 6, 0, tzinfo=dt_timezone.utc)):
            home_back_auto = client.get(reverse('store:home')).content.decode('utf-8')
            assert 'data-mode="AUTO"' in home_back_auto
            assert 'data-season="SUMMER"' in home_back_auto
            assert 'data-enabled="true"' in home_back_auto

    def test_customer_isolation_and_admin_calendar_permissions(self, client, cust_a, cust_b, admin_user):
        # Customer cannot modify Admin seasonal calendar
        assert client.login(username=cust_a.email, password='StrongPass!123')
        assert client.get(reverse('dashboard:admin_settings')).status_code == 302

        # Customer A selects MANUAL SPRING; Customer B stays AUTO
        client.post(
            reverse('accounts:seasonal_preference_update'),
            data=json.dumps({'selection_mode': 'MANUAL', 'preferred_season': 'SPRING'}),
            content_type='application/json',
        )
        client.force_login(cust_b, backend='django.contrib.auth.backends.ModelBackend')
        with patch('accounts.seasonal_service._now', return_value=datetime(2026, 10, 20, 6, 0, tzinfo=dt_timezone.utc)):
            home_b = client.get(reverse('store:home')).content.decode('utf-8')
            assert 'data-mode="AUTO"' in home_b
            assert 'data-season="AUTUMN"' in home_b

        # Admin can configure global seasonal calendar
        client.force_login(admin_user, backend='django.contrib.auth.backends.ModelBackend')
        site = SiteSettings.get_solo()
        site.seasonal_calendar = {'SPRING': {'start': '01-15', 'end': '03-31'}, 'WINTER': {'start': '12-01', 'end': '01-14'}}
        site.save()
        with patch('accounts.seasonal_service._now', return_value=datetime(2026, 1, 20, 6, 0, tzinfo=dt_timezone.utc)):
            assert resolve_customer_seasonal_experience(cust_b)['active_season'] == 'SPRING'
