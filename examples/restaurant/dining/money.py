from django.conf import settings
from django.utils.formats import number_format


def money(amount):
    """As in "€6.50". ``RESTAURANT["MONEY"]`` in the settings has the pattern."""
    pattern = getattr(settings, "RESTAURANT", {}).get("MONEY", "€{}")
    return pattern.format(number_format(amount, 2, force_grouping=True))
