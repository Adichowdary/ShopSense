/**
 * ShopSense Customer Homepage – 3D Depth Snowstorm Engine
 * Renders ONLY on templates/storefront/home.html.
 *
 * Features:
 * - 3D perspective depth (z-layers: far, mid, near) scaling size, speed, and opacity
 * - Natural left-to-right wind drift + smooth sinusoidal gusts
 * - Subtle crystal rotation on foreground flakes
 * - Theme-aware colors via MutationObserver on <html data-theme="...">
 * - Single requestAnimationFrame loop, pauses when tab is hidden
 * - Respects prefers-reduced-motion (renders static atmospheric frame)
 * - Device-adaptive particle counts (desktop / tablet / mobile without blur)
 */
(function () {
    'use strict';

    var canvas = document.getElementById('shopsenseSnowCanvas');
    if (!canvas) return;

    var ctx = null;
    try {
        ctx = canvas.getContext('2d', { alpha: true });
    } catch (e) {
        ctx = null;
    }

    if (!ctx) {
        document.documentElement.classList.add('no-snow-canvas');
        return;
    }

    var reducedMotionQuery = window.matchMedia
        ? window.matchMedia('(prefers-reduced-motion: reduce)')
        : null;
    var prefersReducedMotion = reducedMotionQuery ? reducedMotionQuery.matches : false;

    var state = {
        width: 0,
        height: 0,
        dpr: 1,
        particles: [],
        rafId: null,
        lastTime: 0,
        gustTime: 0,
        isDark: document.documentElement.getAttribute('data-theme') === 'dark',
        isMobile: false,
        destroyed: false,
    };

    var LIGHT_PALETTE = [
        'rgba(100, 116, 139, ',  // Cool slate-grey (visible on #F5F1E8 / #FFFFFF)
        'rgba(148, 163, 184, ',  // Soft winter silver-blue
        'rgba(186, 210, 232, ',  // Crisp frost blue
        'rgba(255, 255, 255, ',  // Pure white (pops over dark hero & images)
    ];

    var DARK_PALETTE = [
        'rgba(255, 255, 255, ',  // Crisp snow white
        'rgba(224, 242, 254, ',  // Icy sky blue
        'rgba(186, 230, 253, ',  // Soft frost cyan
    ];

    function getTargetCount(width) {
        if (width < 768) return 45;
        if (width < 1024) return 95;
        return 175;
    }

    function createParticle(randomY) {
        // z in [0.15, 1.0]: 0.15 = distant background, 1.0 = close foreground
        var z = 0.15 + Math.pow(Math.random(), 1.35) * 0.85;
        var baseRadius = 0.9 + z * 2.8;
        var palette = state.isDark ? DARK_PALETTE : LIGHT_PALETTE;
        var colorIdx = Math.floor(Math.random() * palette.length);

        return {
            x: Math.random() * (state.width + 80) - 40,
            y: randomY ? Math.random() * state.height : -10 - Math.random() * 40,
            z: z,
            radius: baseRadius,
            vy: (26 + z * 68) * (0.85 + Math.random() * 0.3),
            vx: (12 + z * 26) * (0.8 + Math.random() * 0.4), // Natural left-to-right wind
            swayAmp: 6 + z * 16,
            swayFreq: 0.6 + Math.random() * 1.1,
            swayPhase: Math.random() * Math.PI * 2,
            rot: Math.random() * Math.PI * 2,
            rotSpeed: (Math.random() - 0.5) * 0.9 * z,
            alpha: state.isDark ? (0.28 + z * 0.52) : (0.26 + z * 0.44),
            colorIdx: colorIdx,
            isCrystal: !state.isMobile && z > 0.78 && Math.random() > 0.55,
        };
    }

    function syncParticleCount() {
        var target = getTargetCount(state.width);
        var current = state.particles.length;
        if (current < target) {
            for (var i = current; i < target; i++) {
                state.particles.push(createParticle(true));
            }
        } else if (current > target) {
            state.particles.length = target;
        }
    }

    function resize() {
        var w = window.innerWidth || document.documentElement.clientWidth || 1280;
        var h = window.innerHeight || document.documentElement.clientHeight || 800;
        var dpr = Math.min(window.devicePixelRatio || 1, w < 768 ? 1.5 : 2);

        state.width = w;
        state.height = h;
        state.dpr = dpr;
        state.isMobile = w < 768;

        canvas.width = Math.floor(w * dpr);
        canvas.height = Math.floor(h * dpr);
        ctx.setTransform(dpr, 0, 0, dpr, 0, 0);

        syncParticleCount();
        if (prefersReducedMotion) {
            renderFrame(0);
        }
    }

    function drawCrystal(p, colorPrefix) {
        ctx.save();
        ctx.translate(p.x, p.y);
        ctx.rotate(p.rot);
        ctx.strokeStyle = colorPrefix + p.alpha.toFixed(3) + ')';
        ctx.lineWidth = Math.max(0.7, p.radius * 0.24);
        ctx.lineCap = 'round';

        var r = p.radius * 1.15;
        ctx.beginPath();
        for (var k = 0; k < 3; k++) {
            var angle = (k * Math.PI) / 3;
            var dx = Math.cos(angle) * r;
            var dy = Math.sin(angle) * r;
            ctx.moveTo(-dx, -dy);
            ctx.lineTo(dx, dy);
        }
        ctx.stroke();
        ctx.restore();
    }

    function renderFrame(dt) {
        ctx.clearRect(0, 0, state.width, state.height);

        var palette = state.isDark ? DARK_PALETTE : LIGHT_PALETTE;
        var windGust = Math.sin(state.gustTime * 0.35) * 14 + Math.sin(state.gustTime * 0.85) * 6;

        for (var i = 0; i < state.particles.length; i++) {
            var p = state.particles[i];

            if (dt > 0) {
                p.swayPhase += p.swayFreq * dt;
                p.rot += p.rotSpeed * dt;
                p.y += p.vy * dt;
                p.x += (p.vx + windGust * p.z + Math.sin(p.swayPhase) * p.swayAmp) * dt;

                if (p.y > state.height + 16) {
                    p.y = -12;
                    p.x = Math.random() * (state.width + 80) - 40;
                }
                if (p.x > state.width + 24) {
                    p.x = -18;
                } else if (p.x < -24) {
                    p.x = state.width + 18;
                }
            }

            var colorPrefix = palette[p.colorIdx % palette.length];

            if (p.isCrystal) {
                drawCrystal(p, colorPrefix);
            } else {
                ctx.beginPath();
                ctx.arc(p.x, p.y, p.radius, 0, Math.PI * 2);
                ctx.fillStyle = colorPrefix + p.alpha.toFixed(3) + ')';
                ctx.fill();
            }
        }
    }

    function tick(now) {
        if (state.destroyed || prefersReducedMotion || document.hidden) {
            state.rafId = null;
            return;
        }

        if (!state.lastTime) {
            state.lastTime = now;
        }
        // Cap delta time to 50ms to prevent particle jumps after tab switches
        var dt = Math.min((now - state.lastTime) / 1000, 0.05);
        state.lastTime = now;
        state.gustTime += dt;

        renderFrame(dt);
        state.rafId = window.requestAnimationFrame(tick);
    }

    function startLoop() {
        if (state.destroyed || prefersReducedMotion || document.hidden) return;
        if (!state.rafId) {
            state.lastTime = 0;
            state.rafId = window.requestAnimationFrame(tick);
        }
    }

    function stopLoop() {
        if (state.rafId) {
            window.cancelAnimationFrame(state.rafId);
            state.rafId = null;
        }
    }

    // Observe theme changes on <html> so snowflakes adapt immediately
    var themeObserver = null;
    if (window.MutationObserver) {
        themeObserver = new MutationObserver(function (mutations) {
            for (var m = 0; m < mutations.length; m++) {
                if (mutations[m].attributeName === 'data-theme') {
                    state.isDark = document.documentElement.getAttribute('data-theme') === 'dark';
                    if (prefersReducedMotion) {
                        renderFrame(0);
                    }
                    break;
                }
            }
        });
        themeObserver.observe(document.documentElement, { attributes: true, attributeFilter: ['data-theme'] });
    }

    var resizeTimer = null;
    function onResize() {
        if (resizeTimer) clearTimeout(resizeTimer);
        resizeTimer = setTimeout(resize, 120);
    }

    function onVisibilityChange() {
        if (document.hidden) {
            stopLoop();
        } else {
            startLoop();
        }
    }

    function onReducedMotionChange(e) {
        prefersReducedMotion = e.matches;
        if (prefersReducedMotion) {
            stopLoop();
            renderFrame(0);
        } else {
            startLoop();
        }
    }

    function cleanup() {
        state.destroyed = true;
        stopLoop();
        window.removeEventListener('resize', onResize);
        document.removeEventListener('visibilitychange', onVisibilityChange);
        window.removeEventListener('pagehide', cleanup);
        if (themeObserver) {
            themeObserver.disconnect();
            themeObserver = null;
        }
        if (reducedMotionQuery && reducedMotionQuery.removeEventListener) {
            reducedMotionQuery.removeEventListener('change', onReducedMotionChange);
        }
    }

    window.addEventListener('resize', onResize, { passive: true });
    document.addEventListener('visibilitychange', onVisibilityChange);
    window.addEventListener('pagehide', cleanup);
    if (reducedMotionQuery && reducedMotionQuery.addEventListener) {
        reducedMotionQuery.addEventListener('change', onReducedMotionChange);
    }

    // Initialize after first paint so product images and hero render without delay
    function init() {
        resize();
        if (prefersReducedMotion) {
            renderFrame(0);
        } else {
            startLoop();
        }
    }

    if (window.requestIdleCallback) {
        window.requestIdleCallback(init, { timeout: 300 });
    } else {
        setTimeout(init, 60);
    }
})();
