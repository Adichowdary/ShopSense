/**
 * ShopSense – 3D Seasonal Experience & Particle Engine
 * Supports:
 * - Spring (PETALS)
 * - Summer (SUNLIGHT)
 * - Monsoon (RAINDROPS + ripples)
 * - Autumn (LEAVES)
 * - Winter (SNOWFALL)
 * - Festive Collection (FESTIVE_LIGHTS)
 *
 * Strictly decorative: pointer-events: none, tab-visibility pause,
 * prefers-reduced-motion support, and clean OFF switch teardown.
 */
(function () {
    'use strict';

    var SEASON_META = {
        SPRING: {
            effect: 'PETALS',
            tagline: 'Spring Blossom Edit',
            headline: 'Fresh Botanicals, Pastels & Spring Craftsmanship'
        },
        SUMMER: {
            effect: 'SUNLIGHT',
            tagline: 'Golden Summer Edit',
            headline: 'Sun-Drenched Linen, Breathable Weaves & Outdoor Living'
        },
        MONSOON: {
            effect: 'RAINDROPS',
            tagline: 'Monsoon Sanctuary Edit',
            headline: 'Cozy Aromas, Weatherproof Essentials & Warm Brews'
        },
        AUTUMN: {
            effect: 'LEAVES',
            tagline: 'Autumn Harvest Edit',
            headline: 'Earthy Terracotta, Handwoven Textures & Warm Accents'
        },
        WINTER: {
            effect: 'SNOWFALL',
            tagline: 'Autumn / Winter Curated Edit',
            headline: 'Refined Aesthetics for Fashion, Living & Home'
        },
        FESTIVE: {
            effect: 'FESTIVE_LIGHTS',
            tagline: 'Festive Celebration Edit',
            headline: 'Illuminated Heritage Brass, Silks & Gifting Collections'
        }
    };

    var INTENSITY_FACTOR = { LOW: 0.45, MEDIUM: 1.0, HIGH: 1.45 };

    function getCookie(name) {
        var match = document.cookie.match(new RegExp('(^| )' + name + '=([^;]+)'));
        return match ? decodeURIComponent(match[2]) : '';
    }

    function createSeasonalEngine(canvas, initialConfig) {
        if (!canvas) return null;
        var ctx = null;
        try {
            ctx = canvas.getContext('2d', { alpha: true });
        } catch (e) {
            return null;
        }
        if (!ctx) return null;

        var reducedMotionQuery = window.matchMedia
            ? window.matchMedia('(prefers-reduced-motion: reduce)')
            : null;

        var state = {
            season: initialConfig.season || 'WINTER',
            effect: initialConfig.effect || 'SNOWFALL',
            enabled: initialConfig.enabled !== false,
            intensity: initialConfig.intensity || 'MEDIUM',
            width: 0,
            height: 0,
            dpr: 1,
            particles: [],
            ripples: [],
            rafId: null,
            lastTime: 0,
            elapsed: 0,
            isDark: document.documentElement.getAttribute('data-theme') === 'dark',
            prefersReducedMotion: reducedMotionQuery ? reducedMotionQuery.matches : false,
            destroyed: false
        };

        function targetCount() {
            var base = canvas.id === 'seasonalPreviewCanvas' ? 28 : (window.innerWidth < 768 ? 32 : 58);
            if (state.effect === 'SUNLIGHT' || state.effect === 'FESTIVE_LIGHTS') {
                base = Math.round(base * 0.72);
            }
            var factor = INTENSITY_FACTOR[state.intensity] || 1.0;
            return Math.max(10, Math.round(base * factor));
        }

        function spawnParticle(randomY) {
            var w = state.width || 800;
            var h = state.height || 600;
            var z = Math.random(); // 0 = far, 1 = near
            var p = {
                x: Math.random() * w,
                y: randomY ? Math.random() * h : -20,
                z: z,
                size: 2.5 + z * 5.5,
                speedY: 18 + z * 45,
                speedX: (Math.random() - 0.5) * 20,
                phase: Math.random() * Math.PI * 2,
                rot: Math.random() * Math.PI * 2,
                rotSpeed: (Math.random() - 0.5) * 1.4,
                alpha: 0.35 + z * 0.5
            };

            if (state.effect === 'RAINDROPS') {
                p.speedY = 260 + z * 240;
                p.speedX = -45 - z * 25;
                p.size = 10 + z * 12;
                p.alpha = 0.22 + z * 0.35;
            } else if (state.effect === 'SUNLIGHT') {
                p.y = Math.random() * h;
                p.speedY = -8 - z * 14;
                p.speedX = (Math.random() - 0.5) * 12;
                p.size = 8 + z * 22;
                p.alpha = 0.12 + z * 0.22;
            } else if (state.effect === 'FESTIVE_LIGHTS') {
                p.y = Math.random() * h;
                p.speedY = -12 - z * 22;
                p.speedX = (Math.random() - 0.5) * 14;
                p.size = 3 + z * 7;
                var festiveColors = ['#F59E0B', '#FBBF24', '#10B981', '#F43F5E', '#38BDF8'];
                p.color = festiveColors[Math.floor(Math.random() * festiveColors.length)];
            } else if (state.effect === 'PETALS') {
                var petalColors = ['#F9A8D4', '#F472B6', '#FBCFE8', '#FFF1F2'];
                p.color = petalColors[Math.floor(Math.random() * petalColors.length)];
                p.speedY = 22 + z * 34;
                p.speedX = 10 + z * 18;
            } else if (state.effect === 'LEAVES') {
                var leafColors = ['#EA580C', '#F97316', '#D97706', '#B45309'];
                p.color = leafColors[Math.floor(Math.random() * leafColors.length)];
                p.speedY = 28 + z * 42;
                p.speedX = 12 + z * 22;
                p.size = 5 + z * 7;
            }
            return p;
        }

        function resize() {
            if (canvas.id === 'seasonalPreviewCanvas') {
                var rect = canvas.parentElement.getBoundingClientRect();
                state.width = Math.max(200, rect.width);
                state.height = Math.max(120, rect.height);
            } else {
                state.width = window.innerWidth;
                state.height = window.innerHeight;
            }
            state.dpr = Math.min(window.devicePixelRatio || 1, 1.5);
            canvas.width = Math.round(state.width * state.dpr);
            canvas.height = Math.round(state.height * state.dpr);
            ctx.setTransform(state.dpr, 0, 0, state.dpr, 0, 0);
        }

        function rebuildParticles() {
            state.particles = [];
            state.ripples = [];
            if (!state.enabled) return;
            var count = targetCount();
            for (var i = 0; i < count; i++) {
                state.particles.push(spawnParticle(true));
            }
        }

        function drawParticle(p) {
            ctx.save();
            ctx.globalAlpha = p.alpha;
            if (state.effect === 'SNOWFALL') {
                ctx.fillStyle = state.isDark ? '#E0F2FE' : '#94A3B8';
                ctx.beginPath();
                ctx.arc(p.x, p.y, p.size * 0.55, 0, Math.PI * 2);
                ctx.fill();
            } else if (state.effect === 'PETALS') {
                ctx.translate(p.x, p.y);
                ctx.rotate(p.rot);
                ctx.fillStyle = p.color;
                ctx.beginPath();
                ctx.ellipse(0, 0, p.size * 0.85, p.size * 0.45, 0, 0, Math.PI * 2);
                ctx.fill();
            } else if (state.effect === 'LEAVES') {
                ctx.translate(p.x, p.y);
                ctx.rotate(p.rot);
                ctx.fillStyle = p.color;
                ctx.beginPath();
                ctx.moveTo(0, -p.size);
                ctx.quadraticCurveTo(p.size * 0.9, 0, 0, p.size);
                ctx.quadraticCurveTo(-p.size * 0.9, 0, 0, -p.size);
                ctx.fill();
            } else if (state.effect === 'RAINDROPS') {
                ctx.strokeStyle = state.isDark ? 'rgba(186, 230, 253, 0.7)' : 'rgba(2, 132, 199, 0.45)';
                ctx.lineWidth = 1.2;
                ctx.beginPath();
                ctx.moveTo(p.x, p.y);
                ctx.lineTo(p.x - 3, p.y + p.size);
                ctx.stroke();
            } else if (state.effect === 'SUNLIGHT') {
                var grad = ctx.createRadialGradient(p.x, p.y, 0, p.x, p.y, p.size);
                grad.addColorStop(0, 'rgba(251, 191, 36, 0.75)');
                grad.addColorStop(1, 'rgba(251, 191, 36, 0)');
                ctx.fillStyle = grad;
                ctx.beginPath();
                ctx.arc(p.x, p.y, p.size, 0, Math.PI * 2);
                ctx.fill();
            } else if (state.effect === 'FESTIVE_LIGHTS') {
                var twinkle = 0.65 + 0.35 * Math.sin(state.elapsed * 3.2 + p.phase);
                ctx.globalAlpha = p.alpha * twinkle;
                ctx.fillStyle = p.color;
                ctx.beginPath();
                ctx.arc(p.x, p.y, p.size * 0.65, 0, Math.PI * 2);
                ctx.fill();
            }
            ctx.restore();
        }

        function step(ts) {
            if (state.destroyed || !state.enabled) {
                stop();
                return;
            }
            if (document.hidden) {
                state.lastTime = ts;
                state.rafId = window.requestAnimationFrame(step);
                return;
            }
            var dt = state.lastTime ? Math.min((ts - state.lastTime) / 1000, 0.05) : 0.016;
            state.lastTime = ts;
            state.elapsed += dt;

            ctx.clearRect(0, 0, state.width, state.height);

            for (var i = 0; i < state.particles.length; i++) {
                var p = state.particles[i];
                var sway = Math.sin(state.elapsed * 1.4 + p.phase) * 14 * dt;
                p.x += p.speedX * dt + (state.effect === 'RAINDROPS' ? 0 : sway);
                p.y += p.speedY * dt;
                p.rot += p.rotSpeed * dt;

                if (p.y > state.height + 24) {
                    if (state.effect === 'RAINDROPS' && state.ripples.length < 18 && Math.random() < 0.25) {
                        state.ripples.push({ x: p.x, y: state.height - 10, r: 2, alpha: 0.45 });
                    }
                    p.y = -18;
                    p.x = Math.random() * state.width;
                } else if (p.y < -28) {
                    p.y = state.height + 16;
                    p.x = Math.random() * state.width;
                }
                if (p.x > state.width + 24) p.x = -20;
                if (p.x < -24) p.x = state.width + 20;

                drawParticle(p);
            }

            // Gentle monsoon water ripples
            for (var rIdx = state.ripples.length - 1; rIdx >= 0; rIdx--) {
                var rp = state.ripples[rIdx];
                rp.r += 26 * dt;
                rp.alpha -= 0.6 * dt;
                if (rp.alpha <= 0) {
                    state.ripples.splice(rIdx, 1);
                    continue;
                }
                ctx.save();
                ctx.globalAlpha = rp.alpha;
                ctx.strokeStyle = state.isDark ? '#7DD3FC' : '#0284C7';
                ctx.lineWidth = 1;
                ctx.beginPath();
                ctx.ellipse(rp.x, rp.y, rp.r, rp.r * 0.35, 0, 0, Math.PI * 2);
                ctx.stroke();
                ctx.restore();
            }

            if (!state.prefersReducedMotion) {
                state.rafId = window.requestAnimationFrame(step);
            }
        }

        function stop() {
            if (state.rafId) {
                window.cancelAnimationFrame(state.rafId);
                state.rafId = null;
            }
            ctx.clearRect(0, 0, state.width, state.height);
        }

        function start() {
            stop();
            if (!state.enabled) return;
            rebuildParticles();
            state.lastTime = 0;
            if (state.prefersReducedMotion) {
                // Render a single calm static frame without looping
                for (var i = 0; i < state.particles.length; i++) {
                    drawParticle(state.particles[i]);
                }
                return;
            }
            state.rafId = window.requestAnimationFrame(step);
        }

        function updateConfig(next) {
            if (next.season) state.season = next.season;
            if (next.effect) state.effect = next.effect;
            if (typeof next.enabled === 'boolean') state.enabled = next.enabled;
            if (next.intensity) state.intensity = next.intensity;
            start();
        }

        resize();
        window.addEventListener('resize', resize, { passive: true });
        var observer = new MutationObserver(function () {
            state.isDark = document.documentElement.getAttribute('data-theme') === 'dark';
        });
        observer.observe(document.documentElement, { attributes: true, attributeFilter: ['data-theme'] });

        start();

        return {
            updateConfig: updateConfig,
            stop: stop,
            destroy: function () {
                state.destroyed = true;
                stop();
                observer.disconnect();
                window.removeEventListener('resize', resize);
            }
        };
    }

    // 1. Initialize Homepage 3D Seasonal Canvas & Left-Side Season Navigation
    var homeCanvas = document.getElementById('shopsenseSeasonalCanvas') || document.getElementById('shopsenseSnowCanvas');
    var rootCfgEl = document.getElementById('seasonalExperienceRoot');
    if (homeCanvas && rootCfgEl) {
        var initial = {
            season: rootCfgEl.getAttribute('data-season') || 'WINTER',
            effect: rootCfgEl.getAttribute('data-effect') || 'SNOWFALL',
            enabled: rootCfgEl.getAttribute('data-enabled') !== 'false',
            intensity: rootCfgEl.getAttribute('data-intensity') || 'MEDIUM'
        };
        var homeEngine = createSeasonalEngine(homeCanvas, initial);
        var heroSection = document.getElementById('hero3dSection');
        var heroTagline = document.getElementById('heroSeasonalTagline');
        var heroTitle = document.getElementById('heroSeasonalTitle');
        var toggleBtn = document.getElementById('seasonalToggleBtn');
        var togglePill = document.getElementById('seasonalTogglePill');
        var saveUrl = rootCfgEl.getAttribute('data-save-url');

        function applySeasonUI(season, effect, enabled) {
            rootCfgEl.setAttribute('data-season', season);
            if (heroSection) heroSection.setAttribute('data-season', season);
            var meta = SEASON_META[season];
            if (meta) {
                if (heroTagline) heroTagline.textContent = meta.tagline;
                if (heroTitle) heroTitle.textContent = meta.headline;
            }
            var btns = rootCfgEl.querySelectorAll('.seasonal-nav-btn');
            btns.forEach(function (b) {
                var active = b.getAttribute('data-season') === season;
                b.classList.toggle('is-active', active);
                b.setAttribute('aria-pressed', active ? 'true' : 'false');
            });
            if (togglePill && toggleBtn) {
                togglePill.textContent = enabled ? 'ON' : 'OFF';
                togglePill.classList.toggle('is-off', !enabled);
                toggleBtn.setAttribute('aria-pressed', enabled ? 'true' : 'false');
            }
            if (homeEngine) {
                homeEngine.updateConfig({ season: season, effect: effect, enabled: enabled });
            }
        }

        function persistPreference(payload) {
            if (!saveUrl) return;
            fetch(saveUrl, {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json',
                    'X-CSRFToken': getCookie('csrftoken')
                },
                body: JSON.stringify(payload)
            }).catch(function () {});
        }

        rootCfgEl.querySelectorAll('.seasonal-nav-btn').forEach(function (btn) {
            btn.addEventListener('click', function () {
                var season = btn.getAttribute('data-season');
                var effect = btn.getAttribute('data-effect');
                var enabled = rootCfgEl.getAttribute('data-enabled') !== 'false';
                applySeasonUI(season, effect, enabled);
                persistPreference({ preferred_season: season, preferred_effect: effect });
            });
        });

        if (toggleBtn) {
            toggleBtn.addEventListener('click', function () {
                var currentlyEnabled = rootCfgEl.getAttribute('data-enabled') !== 'false';
                var nextEnabled = !currentlyEnabled;
                rootCfgEl.setAttribute('data-enabled', nextEnabled ? 'true' : 'false');
                var season = rootCfgEl.getAttribute('data-season') || 'WINTER';
                var effect = rootCfgEl.getAttribute('data-effect') || 'SNOWFALL';
                applySeasonUI(season, effect, nextEnabled);
                persistPreference({ animation_enabled: nextEnabled });
            });
        }
    }

    // 2. Initialize Live Preview Canvas & Manual Season Cards inside Customer Account Settings
    var previewCanvas = document.getElementById('seasonalPreviewCanvas');
    if (previewCanvas) {
        var modeSel = document.getElementById('id_selection_mode');
        var seasonSel = document.getElementById('id_preferred_season');
        var effectSel = document.getElementById('id_preferred_effect');
        var intensitySel = document.getElementById('id_animation_intensity');
        var enabledChk = document.getElementById('id_animation_enabled');
        var previewBtn = document.getElementById('previewSeasonalEffectBtn');
        var previewText = document.getElementById('seasonalPreviewStatus');
        var choiceCards = document.querySelectorAll('.seasonal-choice-card');
        var cardsWrap = document.getElementById('manualSeasonCardsWrap');

        var previewEngine = createSeasonalEngine(previewCanvas, {
            season: seasonSel ? seasonSel.value : 'WINTER',
            effect: effectSel ? effectSel.value : 'SNOWFALL',
            enabled: enabledChk ? enabledChk.checked : true,
            intensity: intensitySel ? intensitySel.value : 'MEDIUM'
        });

        function syncChoiceCards() {
            var s = seasonSel ? seasonSel.value : 'WINTER';
            choiceCards.forEach(function (card) {
                var selected = card.getAttribute('data-season') === s;
                card.classList.toggle('is-selected', selected);
                card.setAttribute('aria-pressed', selected ? 'true' : 'false');
            });
            if (cardsWrap && modeSel) {
                cardsWrap.style.opacity = modeSel.value === 'MANUAL' ? '1' : '0.72';
            }
        }

        function refreshPreview() {
            if (!previewEngine) return;
            var s = seasonSel ? seasonSel.value : 'WINTER';
            var e = effectSel ? effectSel.value : 'SNOWFALL';
            var inten = intensitySel ? intensitySel.value : 'MEDIUM';
            var en = enabledChk ? enabledChk.checked : true;
            var m = modeSel ? modeSel.value : 'AUTO';
            previewEngine.updateConfig({ season: s, effect: e, intensity: inten, enabled: en });
            syncChoiceCards();
            if (previewText) {
                previewText.textContent = en
                    ? m + ' • ' + s + ' • ' + e + ' (' + inten + ')'
                    : 'Seasonal animations disabled (OFF)';
            }
        }

        choiceCards.forEach(function (card) {
            card.addEventListener('click', function () {
                var s = card.getAttribute('data-season');
                var e = card.getAttribute('data-effect');
                if (modeSel) modeSel.value = 'MANUAL';
                if (seasonSel) seasonSel.value = s;
                if (effectSel && e) effectSel.value = e;
                refreshPreview();
            });
        });

        if (seasonSel) {
            seasonSel.addEventListener('change', function () {
                var meta = SEASON_META[seasonSel.value];
                if (meta && effectSel) effectSel.value = meta.effect;
                refreshPreview();
            });
        }
        if (modeSel) modeSel.addEventListener('change', refreshPreview);
        if (previewBtn) previewBtn.addEventListener('click', refreshPreview);
        if (effectSel) effectSel.addEventListener('change', refreshPreview);
        if (intensitySel) intensitySel.addEventListener('change', refreshPreview);
        if (enabledChk) enabledChk.addEventListener('change', refreshPreview);
        syncChoiceCards();
    }
})();
