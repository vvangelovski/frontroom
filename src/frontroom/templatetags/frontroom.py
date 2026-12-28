from django import template
from django.conf import settings
from django.utils.html import format_html

from ..conf import setting

register = template.Library()


@register.simple_tag
def site_name():
    return settings.WAGTAIL_SITE_NAME


@register.simple_tag
def frontroom_setting(name):
    return setting(name)


@register.simple_tag(takes_context=True)
def query(context, **changes):
    """The address of this page with other filters, such as {% query kind="bikes" %}."""
    found = context["request"].GET.copy()
    for name, value in changes.items():
        if value in (None, ""):
            found.pop(name, None)
        else:
            found[name] = value
    return f"?{found.urlencode()}"


@register.simple_tag
def map_tiles():
    """OpenStreetMap's own servers are for light use. ``FRONTROOM["TILES"]`` names another."""
    return format_html(
        'data-tiles="{}" data-credit="{}"', setting("TILES"), setting("TILES_CREDIT")
    )
