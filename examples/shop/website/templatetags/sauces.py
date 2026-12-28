from django import template

from website.basket import Basket

register = template.Library()

# How far the typeface has melted, for each heat. It has an axis for that, see fonts/.
MELTED = {1: 1979, 2: 2005, 3: 2021, 4: 2032, 5: 2045}


@register.simple_tag(takes_context=True)
def basket_count(context):
    request = context.get("request")
    return Basket(request).count if hasattr(request, "session") else 0


@register.filter
def melted(product):
    return MELTED[product.heat]


@register.filter
def euros(amount):
    """€9 and €9.50, but never €9.5."""
    return f"€{amount:.0f}" if amount == int(amount) else f"€{amount:.2f}"
