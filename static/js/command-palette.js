/**
 * ShopSense 2027 Role-Aware Command Palette (Ctrl+K / Cmd+K)
 * Provides instant keyboard and click navigation tailored to the user's active role.
 */
(function () {
    'use strict';

    function initCommandPalette() {
        var backdrop = document.getElementById('cmdk-backdrop');
        var input = document.getElementById('cmdk-input');
        var emptyState = document.getElementById('cmdk-empty');
        if (!backdrop || !input) return;

        var items = Array.prototype.slice.call(backdrop.querySelectorAll('.cmdk-item'));
        var groups = Array.prototype.slice.call(backdrop.querySelectorAll('.cmdk-group'));
        var triggers = Array.prototype.slice.call(document.querySelectorAll('[data-cmdk-open]'));
        var selectedIndex = 0;

        function getVisibleItems() {
            return items.filter(function (el) {
                return el.style.display !== 'none';
            });
        }

        function updateSelection(newIndex) {
            var visible = getVisibleItems();
            items.forEach(function (el) {
                el.classList.remove('is-selected');
            });
            if (visible.length === 0) {
                selectedIndex = -1;
                return;
            }
            if (newIndex < 0) newIndex = visible.length - 1;
            if (newIndex >= visible.length) newIndex = 0;
            selectedIndex = newIndex;
            var active = visible[selectedIndex];
            active.classList.add('is-selected');
            active.scrollIntoView({ block: 'nearest' });
        }

        function filterItems(query) {
            var q = (query || '').trim().toLowerCase();
            var visibleCount = 0;

            items.forEach(function (el) {
                var haystack = (el.getAttribute('data-keywords') || el.textContent || '').toLowerCase();
                var match = !q || haystack.indexOf(q) !== -1;
                el.style.display = match ? 'flex' : 'none';
                if (match) visibleCount++;
            });

            groups.forEach(function (group) {
                var groupItems = Array.prototype.slice.call(group.querySelectorAll('.cmdk-item'));
                var anyVisible = groupItems.some(function (el) {
                    return el.style.display !== 'none';
                });
                group.style.display = anyVisible ? 'block' : 'none';
            });

            if (emptyState) {
                emptyState.style.display = visibleCount === 0 ? 'block' : 'none';
            }
            updateSelection(0);
        }

        function openPalette() {
            backdrop.classList.add('is-open');
            backdrop.setAttribute('aria-hidden', 'false');
            input.value = '';
            filterItems('');
            window.setTimeout(function () {
                input.focus();
            }, 30);
        }

        function closePalette() {
            backdrop.classList.remove('is-open');
            backdrop.setAttribute('aria-hidden', 'true');
        }

        triggers.forEach(function (btn) {
            btn.addEventListener('click', function (e) {
                e.preventDefault();
                openPalette();
            });
        });

        backdrop.addEventListener('click', function (e) {
            if (e.target === backdrop) {
                closePalette();
            }
        });

        input.addEventListener('input', function () {
            filterItems(input.value);
        });

        input.addEventListener('keydown', function (e) {
            if (e.key === 'ArrowDown') {
                e.preventDefault();
                updateSelection(selectedIndex + 1);
            } else if (e.key === 'ArrowUp') {
                e.preventDefault();
                updateSelection(selectedIndex - 1);
            } else if (e.key === 'Enter') {
                var visible = getVisibleItems();
                if (selectedIndex >= 0 && visible[selectedIndex]) {
                    e.preventDefault();
                    window.location.href = visible[selectedIndex].getAttribute('href');
                }
            } else if (e.key === 'Escape') {
                e.preventDefault();
                closePalette();
            }
        });

        document.addEventListener('keydown', function (e) {
            if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') {
                e.preventDefault();
                if (backdrop.classList.contains('is-open')) {
                    closePalette();
                } else {
                    openPalette();
                }
            } else if (e.key === 'Escape' && backdrop.classList.contains('is-open')) {
                closePalette();
            }
        });
    }

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', initCommandPalette);
    } else {
        initCommandPalette();
    }
})();
