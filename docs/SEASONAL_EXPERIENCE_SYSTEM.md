# ShopSense – Seasonal Experience & Customer Animation System

**Module:** Customer Storefront & Account Settings (`accounts`, `catalog`, `dashboard`)  
**Default Timezone:** `Asia/Kolkata` (IST)

---

## 1. Architecture Overview

ShopSense separates seasonal configuration from storefront rendering using a single authoritative server-side resolver ([accounts/seasonal_service.py](file:///c:/Users/adich/OneDrive/Desktop/infosys%20project/accounts/seasonal_service.py)):

1. **No Homepage Sidebar Clutter:** The customer homepage (`templates/storefront/home.html`) renders the active seasonal theme, canvas animation, and a small non-intrusive pill linking to **Customer Settings → Appearance & Experience → Seasonal Experience**.
2. **Server-Side Resolution (`resolve_customer_seasonal_experience`):**
   - **Automatic Mode (`AUTO`):** Computes the local date in the customer's configured timezone (`Asia/Kolkata` default) and matches it against the Admin-configured Indian seasonal calendar (supporting December-to-January year wraparound).
   - **Manual Mode (`MANUAL`):** Always uses the customer's saved `preferred_season` and `preferred_effect`, never overwritten by date changes.
   - **Global Admin Override:** Respects `SiteSettings.seasonal_experience_enabled` and `SiteSettings.seasonal_calendar`.

---

## 2. Supported Seasons & Indian Calendar Defaults (`Asia/Kolkata`)

| Season | Default Dates (`MM-DD`) | Default Effect | Visual Identity |
|---|---|---|---|
| **Spring 🌸** | `02-01` to `03-31` | `PETALS` | Floating pink/blossom petals, soft green & pink glow |
| **Summer ☀️** | `04-01` to `06-30` | `SUNLIGHT` | Warm golden sunlight orbs & radiant glow |
| **Monsoon 🌧️** | `07-01` to `09-30` | `RAINDROPS` | Lightweight diagonal raindrops & surface ripples |
| **Autumn 🍂** | `10-01` to `11-30` | `LEAVES` | Falling orange/amber leaves with sinusoidal wind drift |
| **Winter ❄️** | `12-01` to `01-31` | `SNOWFALL` | 3D z-layered snowfall & crisp frost atmosphere |
| **Festive Collection ✨** | Manual / Admin | `FESTIVE_LIGHTS` | Twinkling celebration sparkles & warm golden lights |

---

## 3. Database Changes & Migrations

1. **`accounts.CustomerAccountSettings`** (`accounts/migrations/0003_*`, `0004_*`):
   - `selection_mode` (`AUTO` / `MANUAL`, default `AUTO`)
   - `preferred_season` (`SPRING`, `SUMMER`, `MONSOON`, `AUTUMN`, `WINTER`, `FESTIVE`)
   - `preferred_effect` (`PETALS`, `SUNLIGHT`, `RAINDROPS`, `LEAVES`, `SNOWFALL`, `FESTIVE_LIGHTS`)
   - `animation_enabled` (Boolean, default `True`)
   - `animation_intensity` (`LOW`, `MEDIUM`, `HIGH`, default `MEDIUM`)
   - `timezone` (default `'Asia/Kolkata'`)
2. **`dashboard.SiteSettings`** (`dashboard/migrations/0002_*`):
   - `seasonal_experience_enabled`, `default_season`, `default_animation_effect`, `seasonal_calendar` (`JSONField`).

---

## 4. Customer & Admin Controls

- **Customer Settings (`/accounts/settings/#section-appearance`):**
  - Enable/Disable Seasonal Animations (`OFF` cancels `requestAnimationFrame` and renders zero particles while preserving the selected season).
  - Switch between **Automatic (By Date)** and **Manual Selection** (with 6 clickable season cards).
  - Customize animation effect, intensity (`Low`, `Medium`, `High`), timezone, live preview (`#seasonalPreviewCanvas`), **Save Settings**, and **Reset to Default**.
- **Admin Settings (`/dashboard/settings/`):**
  - Configure global seasonal availability, fallback defaults, and `MM-DD` seasonal calendar ranges.

---

## 5. Performance & Accessibility

- `pointer-events: none` on `#shopsenseSnowCanvas` guarantees zero interference with product clicks, search, cart, or checkout.
- Pauses `requestAnimationFrame` automatically when `document.hidden === true`.
- Respects `@media (prefers-reduced-motion: reduce)` (renders a calm static frame without looping).
- Caps particle counts by viewport width and `animation_intensity`.
- Full Light Mode and Strict Dark Mode (`[data-theme="dark"]`) compatibility.

---

## 6. Automated Verification

- `pytest tests/test_seasonal_experience.py -v`: **`15 passed`** (covering all Indian calendar boundaries, Dec–Jan wraparound, `Asia/Kolkata` vs `UTC` midnight boundary, `AUTO <-> MANUAL` switching, `OFF` switch, customer isolation, and Admin calendar overrides using mocked dates).
- `pytest tests/ --tb=short -q`: **`373 passed in 17.99s`** (`0 failed`, `0 skipped`).
