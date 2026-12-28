"""An example's own settings, with the database and the processes of a real server. Used by servers.py."""

import json
import os
from importlib import import_module

LAB = json.loads(os.environ["LAB"])
base = import_module(LAB["settings"])
globals().update({name: getattr(base, name) for name in dir(base) if name.isupper()})

# Only for the seeds.
DEBUG = LAB["debug"]
SECRET_KEY = "made-up-for-a-server-that-is-gone-in-a-minute"
ALLOWED_HOSTS = ["127.0.0.1", "localhost"]
INSTALLED_APPS = [app for app in INSTALLED_APPS if app != "django.contrib.postgres"]  # noqa: F821
INSTALLED_APPS += ["django.contrib.postgres"]
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": LAB["database"],
        "USER": "lab",
        "HOST": "127.0.0.1",
        "PORT": LAB["postgres"],
        "CONN_MAX_AGE": 60,
        "CONN_HEALTH_CHECKS": True,
    }
}
CACHES = {
    "default": {
        "BACKEND": LAB["cache"],
        "LOCATION": LAB["cache_location"],
        "TIMEOUT": 600,
        **({} if "Redis" in LAB["cache"] else {"OPTIONS": {"MAX_ENTRIES": 10_000}}),
    }
}
MEDIA_ROOT = LAB["folder"] + "/media"
EMAIL_BACKEND = "django.core.mail.backends.dummy.EmailBackend"
MIDDLEWARE = [
    *LAB["middleware"],
    MIDDLEWARE[0],  # noqa: F821
    "whitenoise.middleware.WhiteNoiseMiddleware",
    *MIDDLEWARE[1:],  # noqa: F821
]
WHITENOISE_USE_FINDERS = True
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {"console": {"class": "logging.StreamHandler"}},
    "root": {"handlers": ["console"], "level": "WARNING"},
}
globals().update(LAB["more"])
