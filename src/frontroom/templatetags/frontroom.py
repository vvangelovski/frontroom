from django import template
from django.conf import settings
from django.utils.html import format_html

from ..conf import setting
from ..datablocks import DataPageMixin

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
    page = context.get("page")
    if isinstance(page, DataPageMixin):
        for placed in page.get_data_blocks():
            if placed.value is value:
                return f"block-{placed.id}"
    return f"block-{getattr(child, 'id', None)}"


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
