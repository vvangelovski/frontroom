import logging
import re

from django.apps import AppConfig

SECRETS = re.compile(r"(/appointment/link/|/bookings/)[^/\s?\"]+")


class HideLinks(logging.Filter):
    """Whoever reads the log could use the addresses in it. A server in front has a log of its own."""

    def filter(self, record):
        def hide(value):
            return SECRETS.sub(r"\1…", value) if isinstance(value, str) else value

        record.msg = hide(record.msg)
        if isinstance(record.args, tuple):
            record.args = tuple(hide(value) for value in record.args)
        return True


class WebsiteConfig(AppConfig):
    name = "website"
    default_auto_field = "django.db.models.BigAutoField"

    def ready(self):
        for name in ["django.server", "django.request"]:
            logging.getLogger(name).addFilter(HideLinks())
