"""
Context processors for ShopSense Orders app.
"""

from django.db.models import Sum

from .models import CartItem


def cart_context(request):
    """Provide cart total items count to all templates."""
    cart_items_count = 0
    if request.user.is_authenticated:
        try:
            cart_items_count = (
                CartItem.objects.filter(cart__user=request.user).aggregate(total=Sum('quantity'))['total'] or 0
            )
        except Exception:
            cart_items_count = 0

    return {
        'cart_items_count': cart_items_count,
    }
