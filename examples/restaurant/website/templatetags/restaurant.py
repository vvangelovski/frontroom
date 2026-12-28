from django import template

from dining.models import Branch
from dining.money import money

register = template.Library()
register.filter("money", money)


@register.simple_tag
def few_branches():
    """For the menu at the top. With more than three, it has one link to all of them instead."""
    found = list(Branch.objects.public()[:4])
    return found if len(found) < 4 else []
