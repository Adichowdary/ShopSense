"""
Centralized Seasonal Experience configuration and resolution service.
Uses Indian seasonal calendar conventions and Asia/Kolkata timezone by default.
"""

from datetime import date, datetime
from zoneinfo import ZoneInfo

from django.utils import timezone as dj_timezone

DEFAULT_TIMEZONE = 'Asia/Kolkata'

DEFAULT_INDIAN_CALENDAR = {
    'SPRING': {'start': '02-01', 'end': '03-31'},
    'SUMMER': {'start': '04-01', 'end': '06-30'},
    'MONSOON': {'start': '07-01', 'end': '09-30'},
    'AUTUMN': {'start': '10-01', 'end': '11-30'},
    'WINTER': {'start': '12-01', 'end': '01-31'},
}

SEASON_DEFAULT_EFFECTS = {
    'SPRING': 'PETALS',
    'SUMMER': 'SUNLIGHT',
    'MONSOON': 'RAINDROPS',
    'AUTUMN': 'LEAVES',
    'WINTER': 'SNOWFALL',
    'FESTIVE': 'FESTIVE_LIGHTS',
}

SEASONS_CATALOG = [
    {
        'key': 'SPRING',
        'label': 'Spring',
        'emoji': '🌸',
        'effect': 'PETALS',
        'icon': 'flower-2',
        'tagline': 'Spring Blossom Edit',
        'headline': 'Fresh Botanicals, Pastels & Spring Craftsmanship',
    },
    {
        'key': 'SUMMER',
        'label': 'Summer',
        'emoji': '☀️',
        'effect': 'SUNLIGHT',
        'icon': 'sun',
        'tagline': 'Golden Summer Edit',
        'headline': 'Sun-Drenched Linen, Breathable Weaves & Outdoor Living',
    },
    {
        'key': 'MONSOON',
        'label': 'Monsoon',
        'emoji': '🌧️',
        'effect': 'RAINDROPS',
        'icon': 'cloud-rain',
        'tagline': 'Monsoon Sanctuary Edit',
        'headline': 'Cozy Aromas, Weatherproof Essentials & Warm Brews',
    },
    {
        'key': 'AUTUMN',
        'label': 'Autumn',
        'emoji': '🍂',
        'effect': 'LEAVES',
        'icon': 'leaf',
        'tagline': 'Autumn Harvest Edit',
        'headline': 'Earthy Terracotta, Handwoven Textures & Warm Accents',
    },
    {
        'key': 'WINTER',
        'label': 'Winter',
        'emoji': '❄️',
        'effect': 'SNOWFALL',
        'icon': 'snowflake',
        'tagline': 'Winter Curated Edit',
        'headline': 'Refined Aesthetics for Fashion, Living & Home',
    },
    {
        'key': 'FESTIVE',
        'label': 'Festive Collection',
        'emoji': '✨',
        'effect': 'FESTIVE_LIGHTS',
        'icon': 'sparkles',
        'tagline': 'Festive Celebration Edit',
        'headline': 'Illuminated Heritage Brass, Silks & Gifting Collections',
    },
]

SEASON_META_BY_KEY = {item['key']: item for item in SEASONS_CATALOG}


def get_effective_calendar(site_settings=None) -> dict:
    """Merge admin-configured calendar overrides over the Indian seasonal defaults."""
    calendar = {k: dict(v) for k, v in DEFAULT_INDIAN_CALENDAR.items()}
    if site_settings is not None and isinstance(getattr(site_settings, 'seasonal_calendar', None), dict):
        for season_key, bounds in site_settings.seasonal_calendar.items():
            if season_key in calendar and isinstance(bounds, dict):
                start = bounds.get('start')
                end = bounds.get('end')
                if _is_valid_mmdd(start) and _is_valid_mmdd(end):
                    calendar[season_key] = {'start': start, 'end': end}
    return calendar


def _is_valid_mmdd(value: str) -> bool:
    if not isinstance(value, str) or len(value) != 5 or value[2] != '-':
        return False
    try:
        month, day = int(value[:2]), int(value[3:])
        date(2024, month, day)
        return True
    except ValueError:
        return False


def _mmdd_tuple(value: str) -> tuple[int, int]:
    return int(value[:2]), int(value[3:])


def _in_mmdd_range(target_mmdd: tuple[int, int], start_mmdd: tuple[int, int], end_mmdd: tuple[int, int]) -> bool:
    if start_mmdd <= end_mmdd:
        return start_mmdd <= target_mmdd <= end_mmdd
    # Year-wraparound range (e.g., Winter: 12-01 to 01-31)
    return target_mmdd >= start_mmdd or target_mmdd <= end_mmdd


def _now():
    return dj_timezone.now()


def get_local_date(tz_name: str = DEFAULT_TIMEZONE, current_dt: datetime | None = None) -> date:
    """Return local calendar date in the specified timezone (default Asia/Kolkata)."""
    try:
        tz = ZoneInfo(tz_name or DEFAULT_TIMEZONE)
    except Exception:
        tz = ZoneInfo(DEFAULT_TIMEZONE)

    dt = current_dt or _now()
    if isinstance(dt, date) and not isinstance(dt, datetime):
        return dt
    if dj_timezone.is_naive(dt):
        dt = dj_timezone.make_aware(dt, ZoneInfo('UTC'))
    return dt.astimezone(tz).date()


def detect_season_for_date(
    target_date: date | None = None,
    tz_name: str = DEFAULT_TIMEZONE,
    calendar: dict | None = None,
    fallback_season: str = 'WINTER',
) -> str:
    """Determine active season for a date using the configured seasonal calendar."""
    resolved_date = target_date if isinstance(target_date, date) and not isinstance(target_date, datetime) else get_local_date(tz_name, target_date)
    cal = calendar or DEFAULT_INDIAN_CALENDAR
    mmdd = (resolved_date.month, resolved_date.day)

    for season_key, bounds in cal.items():
        start = bounds.get('start')
        end = bounds.get('end')
        if _is_valid_mmdd(start) and _is_valid_mmdd(end):
            if _in_mmdd_range(mmdd, _mmdd_tuple(start), _mmdd_tuple(end)):
                return season_key
    return fallback_season


def resolve_customer_seasonal_experience(user=None, current_dt: datetime | None = None) -> dict:
    """
    Resolve effective seasonal configuration for the customer homepage on the server.
    Respects global Admin SiteSettings, AUTO vs MANUAL mode, and animation_enabled.
    """
    try:
        from dashboard.models import SiteSettings
        site_settings = SiteSettings.get_solo()
    except Exception:
        site_settings = None

    global_enabled = getattr(site_settings, 'seasonal_experience_enabled', True)
    default_season = getattr(site_settings, 'default_season', 'WINTER') or 'WINTER'
    default_effect = getattr(site_settings, 'default_animation_effect', 'SNOWFALL') or 'SNOWFALL'
    calendar = get_effective_calendar(site_settings)

    selection_mode = 'AUTO'
    preferred_season = default_season
    preferred_effect = default_effect
    animation_enabled = True
    animation_intensity = 'MEDIUM'
    tz_name = DEFAULT_TIMEZONE

    if user is not None and getattr(user, 'is_authenticated', False):
        try:
            from accounts.models import CustomerAccountSettings
            prefs = CustomerAccountSettings.get_for_user(user)
            selection_mode = prefs.selection_mode or 'AUTO'
            preferred_season = prefs.preferred_season or default_season
            preferred_effect = prefs.preferred_effect or SEASON_DEFAULT_EFFECTS.get(preferred_season, default_effect)
            animation_enabled = bool(prefs.animation_enabled)
            animation_intensity = prefs.animation_intensity or 'MEDIUM'
            tz_name = prefs.timezone or DEFAULT_TIMEZONE
        except Exception:
            pass

    if selection_mode == 'MANUAL':
        active_season = preferred_season
        active_effect = preferred_effect or SEASON_DEFAULT_EFFECTS.get(active_season, default_effect)
    else:
        active_season = detect_season_for_date(
            tz_name=tz_name,
            calendar=calendar,
            fallback_season=default_season,
            target_date=get_local_date(tz_name, current_dt),
        )
        # In AUTO mode, pair the detected season with its corresponding effect unless user customized style
        active_effect = SEASON_DEFAULT_EFFECTS.get(active_season, default_effect)

    effective_enabled = bool(global_enabled and animation_enabled)
    meta = SEASON_META_BY_KEY.get(active_season, SEASON_META_BY_KEY['WINTER'])

    return {
        'selection_mode': selection_mode,
        'active_season': active_season,
        'preferred_season': preferred_season,
        'preferred_effect': active_effect,
        'animation_enabled': effective_enabled,
        'user_animation_enabled': animation_enabled,
        'global_seasonal_enabled': global_enabled,
        'animation_intensity': animation_intensity,
        'timezone': tz_name,
        'tagline': meta['tagline'],
        'headline': meta['headline'],
        'label': meta['label'],
        'emoji': meta['emoji'],
    }
