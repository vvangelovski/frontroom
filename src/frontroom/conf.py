"""
The settings, all optional::

    FRONTROOM = {
        "DATA_LABEL": "Places",            # The link to Backroom in Wagtail's menu.
        "STYLES": ["website/site.css"],    # Static files, after frontroom/site.css.
        "ICON": "website/icon.svg",        # In the browser's tab.
        "MARK": "website/mark.svg",        # In Wagtail's sidebar, on a dark colour.
        "TILES": "https://…/{z}/{x}/{y}.png",
        "TILES_CREDIT": "© …",             # HTML, on the map.
    }
"""

from django.conf import settings

DEFAULTS = {
    "DATA_LABEL": "Data",
    "STYLES": [],
    "ICON": "",
    "MARK": "",
    "TILES": "https://tile.openstreetmap.org/{z}/{x}/{y}.png",
    "TILES_CREDIT": '© <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>',
}


def setting(name):
    return getattr(settings, "FRONTROOM", {}).get(name, DEFAULTS[name])
