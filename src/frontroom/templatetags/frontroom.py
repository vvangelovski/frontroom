from django import template
from django.conf import settings
from django.utils.html import format_html

from ..conf import setting
from ..datablocks import get_queries

register = template.Library()


@register.simple_tag
def site_name():
    return settings.WAGTAIL_SITE_NAME


@register.simple_tag
def frontroom_setting(name):
    return setting(name)


@register.simple_tag(takes_context=True)
def block_anchor(context, child):
    """
    The id of the element around a block in a layout, for links and for the way back after a form::

        <section id="{% block_anchor child %}">{% include_block child %}</section>

    ``child`` is an item of a stream, or a field such as ``value.right``.
    """
    value = getattr(child, "value", child)
    placed = get_queries(context.get("page"), context.get("request")).find(value)
    return f"block-{getattr(placed or child, 'id', None)}"


@register.simple_tag(takes_context=True)
def query(context, **changes):
    """
    The address of this page with other filters, such as {% query kind="bikes" %}. In a data block
    only its own change, also if the same block is on the page twice.
    """
    found = context["request"].GET.copy()
    filters = context.get("filters")
    if hasattr(filters, "replaces"):
        for key in filters.replaces:
            found.pop(key, None)
        for key, values in filters.data.lists():
            found.setlist(key, values)
        changes = {filters.add_prefix(name): value for name, value in changes.items()}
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
