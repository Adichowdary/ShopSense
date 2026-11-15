/**
 * ShopSense - Vendor Portal Interactive Scripts
 * Handles live pricing and discount calculation, stock status indicators,
 * multi-image previews with cover selection, and AJAX product actions.
 */

(function () {
    'use strict';

    function init() {
        initPriceCalculator();
        initStockIndicator();
        initImageUploadPreviews();
        initDeleteModalHandlers();
        if (typeof lucide !== 'undefined') {
            try { lucide.createIcons(); } catch (e) {}
        }
    }

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', init);
    } else {
        init();
    }

    // ===== 1. Live Pricing & Discount Calculator =====
    function initPriceCalculator() {
        var regularInput = document.getElementById('id_compare_at_price');
        var sellingInput = document.getElementById('id_price');
        var discountInput = document.getElementById('id_discount_percentage');

        var prevOriginal = document.getElementById('previewOriginal');
        var prevDiscount = document.getElementById('previewDiscount');
        var prevSelling = document.getElementById('previewSelling');

        if (!regularInput || !sellingInput || !discountInput) return;

        function updatePrice(source) {
            var reg = parseFloat(regularInput.value) || 0;
            var sell = parseFloat(sellingInput.value) || 0;
            var disc = parseFloat(discountInput.value) || 0;

            if (source === 'discount' || (disc > 0 && (sell === 0 || source === 'regular'))) {
                if (reg > 0) {
                    sell = reg * (1 - (disc / 100));
                    sellingInput.value = sell.toFixed(2);
                }
            } else if (source === 'selling') {
                if (reg > 0 && sell > 0) {
                    if (reg > sell) {
                        disc = ((reg - sell) / reg) * 100;
                        discountInput.value = disc.toFixed(2);
                    } else {
                        discountInput.value = '0.00';
                    }
                }
            } else if (reg > 0 && disc > 0 && sell === 0) {
                sell = reg * (1 - (disc / 100));
                sellingInput.value = sell.toFixed(2);
            }

            if (prevOriginal) prevOriginal.textContent = '$' + reg.toFixed(2);
            if (prevSelling) prevSelling.textContent = '$' + sell.toFixed(2);
            if (prevDiscount) prevDiscount.textContent = (disc > 0) ? (disc.toFixed(1) + '% OFF') : 'No Discount';
        }

        regularInput.addEventListener('input', function () { updatePrice('regular'); });
        regularInput.addEventListener('change', function () { updatePrice('regular'); });

        sellingInput.addEventListener('input', function () { updatePrice('selling'); });
        sellingInput.addEventListener('change', function () { updatePrice('selling'); });

        discountInput.addEventListener('input', function () { updatePrice('discount'); });
        discountInput.addEventListener('change', function () { updatePrice('discount'); });

        // Initial preview calculation
        updatePrice('initial');
    }

    // ===== 2. Real-Time Stock Status Indicator =====
    function initStockIndicator() {
        var quantityInput = document.getElementById('id_quantity');
        var thresholdInput = document.getElementById('id_low_stock_threshold');
        var stockBadge = document.getElementById('stockStatusBadge');
        var stockText = document.getElementById('stockStatusText');

        if (!quantityInput || !stockBadge || !stockText) return;

        function updateStock() {
            var qty = parseInt(quantityInput.value) || 0;
            var thr = parseInt(thresholdInput ? thresholdInput.value : 10) || 10;

            if (qty === 0) {
                stockBadge.style.backgroundColor = '#FEF2F2';
                stockBadge.style.color = '#EF4444';
                stockBadge.style.borderColor = '#FECACA';
                stockText.textContent = 'Out of Stock (Customers cannot order)';
            } else if (qty <= thr) {
                stockBadge.style.backgroundColor = '#FFFBEB';
                stockBadge.style.color = '#B45309';
                stockBadge.style.borderColor = '#FDE68A';
                stockText.textContent = 'Low Stock Alert (Stock ≤ ' + thr + ')';
            } else {
                stockBadge.style.backgroundColor = '#ECFDF5';
                stockBadge.style.color = '#047857';
                stockBadge.style.borderColor = '#A7F3D0';
                stockText.textContent = 'In Stock & Ready for Fulfillment (' + qty + ' units)';
            }
        }

        quantityInput.addEventListener('input', updateStock);
        quantityInput.addEventListener('change', updateStock);
        if (thresholdInput) {
            thresholdInput.addEventListener('input', updateStock);
            thresholdInput.addEventListener('change', updateStock);
        }
        updateStock();
    }

    // ===== 3. Multi-Image Previews & Primary Selection =====
    function initImageUploadPreviews() {
        var fileInput = document.getElementById('id_product_images');
        var previewContainer = document.getElementById('newImagePreviews');
        var primaryIndexInput = document.getElementById('primaryImageIndex');

        if (!fileInput || !previewContainer || !primaryIndexInput) return;

        fileInput.addEventListener('change', function (e) {
            previewContainer.innerHTML = '';
            var files = Array.from(e.target.files || []);

            files.forEach(function (file, index) {
                if (!file.type.startsWith('image/')) return;
                var reader = new FileReader();
                reader.onload = function (evt) {
                    var item = document.createElement('div');
                    item.className = 'vp-preview-item' + (index === 0 ? ' is-primary' : '');
                    item.innerHTML =
                        '<img src="' + evt.target.result + '" class="vp-preview-img">' +
                        (index === 0 ? '<span class="vp-preview-cover-badge">Cover</span>' : '') +
                        '<div style="margin-top: 6px; width: 100%; text-align: center;">' +
                        '  <label style="font-size: 0.7rem; color: #475569; cursor: pointer;">' +
                        '    <input type="radio" name="new_primary" value="' + index + '" ' + (index === 0 ? 'checked' : '') + '> Cover' +
                        '  </label>' +
                        '</div>';

                    item.querySelector('input[name="new_primary"]').addEventListener('change', function () {
                        primaryIndexInput.value = index;
                        previewContainer.querySelectorAll('.vp-preview-item').forEach(function (el) {
                            el.classList.remove('is-primary');
                            var badge = el.querySelector('.vp-preview-cover-badge');
                            if (badge) badge.remove();
                        });
                        item.classList.add('is-primary');
                        var b = document.createElement('span');
                        b.className = 'vp-preview-cover-badge';
                        b.textContent = 'Cover';
                        item.appendChild(b);
                    });

                    previewContainer.appendChild(item);
                };
                reader.readAsDataURL(file);
            });
        });
    }

    // ===== 4. Delete Confirmation Modal =====
    function initDeleteModalHandlers() {
        window.openDeleteModal = function (productId, productName, productSku) {
            var modal = document.getElementById('deleteModal');
            var form = document.getElementById('deleteProductForm');
            var nameEl = document.getElementById('deleteProductName');
            var skuEl = document.getElementById('deleteProductSku');

            if (!modal || !form) return;
            form.action = '/vendors/products/' + productId + '/delete/';
            if (nameEl) nameEl.textContent = productName;
            if (skuEl) skuEl.textContent = 'SKU: ' + productSku;

            modal.style.display = 'flex';
            modal.removeAttribute('hidden');
        };

        window.closeDeleteModal = function () {
            var modal = document.getElementById('deleteModal');
            if (modal) {
                modal.style.display = 'none';
                modal.setAttribute('hidden', '');
            }
        };
    }
})();

