/**
 * ShopSense — Modular 3D Hero Showcase (Three.js + Parallax + Graceful Fallback)
 * - Lazy-loads Three.js from jsDelivr when hero enters viewport
 * - Pauses rendering when off-screen or tab hidden
 * - Respects prefers-reduced-motion & falls back gracefully if WebGL fails
 */
(function () {
    'use strict';

    var THREE_CDN = 'https://cdn.jsdelivr.net/npm/three@0.160.0/build/three.min.js';

    function initHero3D() {
        var section = document.getElementById('hero3dSection');
        var stage = document.getElementById('hero3dStage');
        var canvas = document.getElementById('hero3dCanvas');
        var cardsLayer = document.getElementById('hero3dCardsLayer');
        if (!section || !stage || !canvas) return;

        var reduceMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
        var isMobile = window.innerWidth < 768;

        // Subtle mouse parallax for CSS 3D product cards
        var targetX = 0;
        var targetY = 0;

        if (!reduceMotion && !isMobile) {
            section.addEventListener('mousemove', function (e) {
                var rect = section.getBoundingClientRect();
                var nx = ((e.clientX - rect.left) / rect.width - 0.5) * 2;
                var ny = ((e.clientY - rect.top) / rect.height - 0.5) * 2;
                targetX = nx;
                targetY = ny;
                if (cardsLayer) {
                    cardsLayer.style.transform =
                        'rotateY(' + (nx * 5).toFixed(2) + 'deg) rotateX(' + (-ny * 4).toFixed(2) + 'deg)';
                }
            });

            section.addEventListener('mouseleave', function () {
                targetX = 0;
                targetY = 0;
                if (cardsLayer) {
                    cardsLayer.style.transform = 'rotateY(0deg) rotateX(0deg)';
                }
            });
        }

        // Check WebGL capability before loading Three.js
        function hasWebGL() {
            try {
                var testCanvas = document.createElement('canvas');
                return !!(
                    window.WebGLRenderingContext &&
                    (testCanvas.getContext('webgl') || testCanvas.getContext('experimental-webgl'))
                );
            } catch (e) {
                return false;
            }
        }

        if (!hasWebGL()) {
            stage.classList.add('no-webgl');
            return;
        }

        var loaded = false;
        function loadThreeAndStart() {
            if (loaded) return;
            loaded = true;

            if (window.THREE) {
                startScene(window.THREE);
                return;
            }

            var script = document.createElement('script');
            script.src = THREE_CDN;
            script.async = true;
            script.onload = function () {
                if (window.THREE) {
                    startScene(window.THREE);
                } else {
                    stage.classList.add('no-webgl');
                }
            };
            script.onerror = function () {
                stage.classList.add('no-webgl');
            };
            document.head.appendChild(script);
        }

        function startScene(THREE) {
            var renderer;
            try {
                renderer = new THREE.WebGLRenderer({
                    canvas: canvas,
                    alpha: true,
                    antialias: !isMobile,
                    powerPreference: 'low-power',
                });
            } catch (err) {
                stage.classList.add('no-webgl');
                return;
            }

            var scene = new THREE.Scene();
            var width = stage.clientWidth || 480;
            var height = stage.clientHeight || 410;
            var camera = new THREE.PerspectiveCamera(42, width / height, 0.1, 100);
            camera.position.set(0, 0.6, 6.2);

            renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 1.75));
            renderer.setSize(width, height, false);

            // Luxury ambient + warm champagne gold & cool blue lighting
            var ambientLight = new THREE.AmbientLight(0xf5f1e8, 0.75);
            scene.add(ambientLight);

            var goldLight = new THREE.PointLight(0xb69a65, 2.4, 18);
            goldLight.position.set(3.2, 2.8, 3.5);
            scene.add(goldLight);

            var blueRimLight = new THREE.PointLight(0x2878d0, 1.8, 16);
            blueRimLight.position.set(-3.4, -1.5, 2.5);
            scene.add(blueRimLight);

            var icyWinterLight = new THREE.PointLight(0x93c5fd, 1.35, 14);
            icyWinterLight.position.set(2.4, 3.4, -1.8);
            scene.add(icyWinterLight);

            // Central Rotating Pedestal Group
            var pedestalGroup = new THREE.Group();
            scene.add(pedestalGroup);

            var baseGeo = new THREE.CylinderGeometry(1.45, 1.6, 0.16, 48);
            var baseMat = new THREE.MeshStandardMaterial({
                color: 0x202c48,
                metalness: 0.65,
                roughness: 0.35,
            });
            var baseMesh = new THREE.Mesh(baseGeo, baseMat);
            baseMesh.position.y = -1.35;
            pedestalGroup.add(baseMesh);

            var ringGeo = new THREE.TorusGeometry(1.52, 0.025, 16, 64);
            var goldMat = new THREE.MeshStandardMaterial({
                color: 0xb69a65,
                metalness: 0.85,
                roughness: 0.22,
            });
            var ringMesh = new THREE.Mesh(ringGeo, goldMat);
            ringMesh.rotation.x = Math.PI / 2;
            ringMesh.position.y = -1.25;
            pedestalGroup.add(ringMesh);

            // Abstract Luxury Floating Objects
            var gemGeo = new THREE.OctahedronGeometry(0.68, 0);
            var gemMat = new THREE.MeshStandardMaterial({
                color: 0xb69a65,
                metalness: 0.78,
                roughness: 0.18,
            });
            var gemMesh = new THREE.Mesh(gemGeo, gemMat);
            gemMesh.position.set(0, 0.15, 0);
            pedestalGroup.add(gemMesh);

            var orbitRingGeo = new THREE.TorusGeometry(1.18, 0.018, 12, 64);
            var orbitRing = new THREE.Mesh(orbitRingGeo, goldMat);
            orbitRing.rotation.x = 1.1;
            orbitRing.rotation.y = 0.4;
            pedestalGroup.add(orbitRing);

            // 3D Winter Snowfall Particles (two depth layers around pedestal)
            var farCount = isMobile ? 45 : 130;
            var farPositions = new Float32Array(farCount * 3);
            var farSpeeds = new Float32Array(farCount);
            var farPhases = new Float32Array(farCount);
            for (var i = 0; i < farCount; i++) {
                farPositions[i * 3] = (Math.random() - 0.5) * 9.5;
                farPositions[i * 3 + 1] = (Math.random() - 0.5) * 6.0;
                farPositions[i * 3 + 2] = (Math.random() - 0.5) * 5.0 - 0.8;
                farSpeeds[i] = 0.32 + Math.random() * 0.45;
                farPhases[i] = Math.random() * Math.PI * 2;
            }
            var farGeo = new THREE.BufferGeometry();
            farGeo.setAttribute('position', new THREE.BufferAttribute(farPositions, 3));
            var farMat = new THREE.PointsMaterial({
                color: 0xe0f2fe,
                size: 0.045,
                transparent: true,
                opacity: 0.65,
            });
            var farSnow = new THREE.Points(farGeo, farMat);
            scene.add(farSnow);

            var nearCount = isMobile ? 20 : 55;
            var nearPositions = new Float32Array(nearCount * 3);
            var nearSpeeds = new Float32Array(nearCount);
            var nearPhases = new Float32Array(nearCount);
            for (var j = 0; j < nearCount; j++) {
                nearPositions[j * 3] = (Math.random() - 0.5) * 8.0;
                nearPositions[j * 3 + 1] = (Math.random() - 0.5) * 5.5;
                nearPositions[j * 3 + 2] = 0.6 + Math.random() * 2.8;
                nearSpeeds[j] = 0.55 + Math.random() * 0.65;
                nearPhases[j] = Math.random() * Math.PI * 2;
            }
            var nearGeo = new THREE.BufferGeometry();
            nearGeo.setAttribute('position', new THREE.BufferAttribute(nearPositions, 3));
            var nearMat = new THREE.PointsMaterial({
                color: 0xffffff,
                size: 0.075,
                transparent: true,
                opacity: 0.82,
            });
            var nearSnow = new THREE.Points(nearGeo, nearMat);
            scene.add(nearSnow);

            // Subtle scroll-based elevation
            var scrollOffset = 0;
            if (!reduceMotion) {
                window.addEventListener(
                    'scroll',
                    function () {
                        var rect = section.getBoundingClientRect();
                        scrollOffset = Math.max(-1, Math.min(1, rect.top / window.innerHeight));
                    },
                    { passive: true }
                );
            }

            // Resize handler
            window.addEventListener('resize', function () {
                var w = stage.clientWidth;
                var h = stage.clientHeight;
                if (w > 0 && h > 0) {
                    camera.aspect = w / h;
                    camera.updateProjectionMatrix();
                    renderer.setSize(w, h, false);
                }
            });

            // Pause animation when invisible or tab hidden
            var isVisible = true;
            if ('IntersectionObserver' in window) {
                var visObserver = new IntersectionObserver(function (entries) {
                    isVisible = entries[0] ? entries[0].isIntersecting : true;
                });
                visObserver.observe(section);
            }

            var clock = new THREE.Clock();
            var prevTime = 0;
            function updateSnowLayer(posAttr, speeds, phases, count, dt, t, windX, xBound, yBound) {
                var arr = posAttr.array;
                for (var idx = 0; idx < count; idx++) {
                    var i3 = idx * 3;
                    arr[i3 + 1] -= speeds[idx] * dt;
                    arr[i3] += (windX + Math.sin(t * 1.1 + phases[idx]) * 0.22) * dt;
                    if (arr[i3 + 1] < -yBound) {
                        arr[i3 + 1] = yBound;
                        arr[i3] = (Math.random() - 0.5) * xBound * 2;
                    }
                    if (arr[i3] > xBound) {
                        arr[i3] = -xBound;
                    }
                }
                posAttr.needsUpdate = true;
            }

            function animate() {
                requestAnimationFrame(animate);
                if (!isVisible || document.hidden) return;

                var t = clock.getElapsedTime();
                var dt = Math.min(t - prevTime, 0.05);
                prevTime = t;

                if (!reduceMotion) {
                    pedestalGroup.rotation.y = t * 0.25 + targetX * 0.35;
                    pedestalGroup.position.y = Math.sin(t * 1.2) * 0.08 - scrollOffset * 0.22;
                    gemMesh.rotation.y = t * 0.5;
                    gemMesh.rotation.x = Math.sin(t * 0.7) * 0.18;
                    orbitRing.rotation.z = t * 0.3;

                    var gust = 0.28 + Math.sin(t * 0.4) * 0.12;
                    updateSnowLayer(farGeo.attributes.position, farSpeeds, farPhases, farCount, dt, t, gust * 0.75, 4.8, 3.0);
                    updateSnowLayer(nearGeo.attributes.position, nearSpeeds, nearPhases, nearCount, dt, t, gust * 1.2, 4.2, 2.8);

                    camera.position.x += (targetX * 0.35 - camera.position.x) * 0.05;
                    camera.position.y += (0.6 - targetY * 0.25 - camera.position.y) * 0.05;
                    camera.lookAt(0, 0, 0);
                }
                renderer.render(scene, camera);
            }

            if (reduceMotion) {
                renderer.render(scene, camera);
            } else {
                animate();
            }
        }

        // Lazy-load Three.js when hero enters viewport
        if ('IntersectionObserver' in window) {
            var loadObs = new IntersectionObserver(
                function (entries) {
                    if (entries[0] && entries[0].isIntersecting) {
                        loadObs.disconnect();
                        loadThreeAndStart();
                    }
                },
                { rootMargin: '120px' }
            );
            loadObs.observe(section);
        } else {
            loadThreeAndStart();
        }
    }

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', initHero3D);
    } else {
        initHero3D();
    }
})();
